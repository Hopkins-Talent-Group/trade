#include "ResearchRun.hpp"
#include "trading/config/SessionFilter.hpp"
#include "trading/strategy/Engine.hpp"

#include <nlohmann/json.hpp>
#include <algorithm>
#include <chrono>
#include <cmath>
#include <fstream>
#include <iomanip>
#include <map>
#include <optional>
#include <set>
#include <sstream>
#include <stdexcept>
#include <string_view>

namespace {
using namespace trading;
using namespace std::chrono;
using json = nlohmann::json;

void require(bool valid, const std::string& message) {
    if (!valid) throw std::invalid_argument(message);
}

sys_seconds utc(const std::string& value) {
    sys_seconds result;
    std::istringstream in(value);
    in >> parse("%FT%TZ", result);
    require(!in.fail() && value.size() == 20 && in.peek() == EOF, "expected UTC YYYY-MM-DDTHH:MM:SSZ");
    return result;
}

double number(const json& value, const char* name, double minimum, double maximum) {
    require(value.is_number(), std::string(name) + " must be numeric");
    const double n = value.get<double>();
    require(std::isfinite(n) && n >= minimum && n <= maximum, std::string("out of range: ") + name);
    return n;
}

struct Settings {
    double fee{1.25};   // illustrative USD per contract, per side
    int slippage{1};    // adverse ticks on market and stop fills
    int maxContracts{1};
    double riskPerTrade{150};
    double equity{100000};
    risk::RiskLimits limits;
};

struct Assessment : ai_filter::IAIClient {
    std::optional<ai_filter::RegimeOutput> result;
    std::string model;
    std::string availableAt;
    std::optional<ai_filter::RegimeOutput> getMarketRegime(
        const std::string&, double, double, const std::string&) override { return result; }
};

Assessment assessment(const json& row, sys_seconds close) {
    Assessment a;
    if (!row.contains("assessment") || row.at("assessment").is_null()) return a;
    const auto& data = row.at("assessment");
    a.model = data.at("model").get<std::string>();
    a.availableAt = data.at("available_at").get<std::string>();
    const auto available = utc(a.availableAt);
    const auto expires = utc(data.at("valid_until").get<std::string>());
    require(!a.model.empty() && expires >= available, "invalid assessment provenance or validity interval");
    using namespace ai_filter;
    static const std::map<std::string, Regime> regimes{
        {"trending", Regime::Trending}, {"ranging", Regime::Ranging}, {"volatile", Regime::Volatile}};
    static const std::map<std::string, Bias> biases{
        {"long", Bias::Long}, {"short", Bias::Short}, {"neutral", Bias::Neutral}};
    static const std::map<std::string, RiskLevel> risks{{"high", RiskLevel::High}, {"low", RiskLevel::Low}};
    const RegimeOutput output{regimes.at(data.at("regime")), biases.at(data.at("bias")), risks.at(data.at("risk_level"))};
    if (available <= close && close <= expires) a.result = output;
    return a;
}

struct Bar {
    std::string symbol, contract, source;
    double open, high, low, close, volume;
    Assessment filter;
    bool last; // supplier may flag an early close
};

struct Frame {
    std::string stamp;
    sys_seconds end;
    std::map<std::string, Bar> bars;
};

Frame readFrame(const json& data, const config::AssetRegistry& assets) {
    Frame frame{};
    frame.stamp = data.at("closed_at").get<std::string>();
    frame.end = utc(frame.stamp);
    require(floor<minutes>(frame.end) == frame.end, "expected one-minute bar boundary");
    const auto& rows = data.at("bars");
    require(rows.is_array() && rows.size() >= 1 && rows.size() <= 2, "expected 1 or 2 bars");
    for (const auto& row : rows) {
        const std::string symbol = row.at("symbol");
        require(symbol == "MGC" || symbol == "MNQ", "expected MGC or MNQ");
        const auto& spec = config::specFor(assets, symbol);
        const auto price = [&](const char* field) {
            const double p = number(row.at(field), field, spec.tickSize, 1e8);
            require(std::abs(p / spec.tickSize - std::round(p / spec.tickSize)) < 1e-6, "off-tick bar price");
            return p;
        };
        Bar bar{symbol, row.at("contract"), row.at("source"), price("open"), price("high"),
                price("low"), price("close"), number(row.at("volume"), "volume", 0, 1e12),
                assessment(row, frame.end), row.value("session_end", false)};
        const std::string_view contract = bar.contract;
        require(contract.starts_with(symbol) && contract.size() > symbol.size() + 1, "expected dated contract for " + symbol);
        const auto expiry = contract.substr(symbol.size());
        const auto year = expiry.substr(1);
        require(std::string_view("FGHJKMNQUVXZ").find(expiry.front()) != std::string_view::npos &&
                (year.size() == 1 || year.size() == 2 || year.size() == 4) &&
                std::all_of(year.begin(), year.end(), [](char c) { return c >= '0' && c <= '9'; }),
                "invalid futures month or year");
        require(!bar.source.empty(), "bar source required");
        require(bar.low <= std::min(bar.open, bar.close) && bar.high >= std::max(bar.open, bar.close),
                "inconsistent OHLC range");
        require(frame.bars.emplace(symbol, bar).second, "duplicate symbol in minute");
    }
    return frame;
}

struct Setup {
    std::string symbol, contract, id;
    strategy::TradeSignal signal;
};

struct Vwap {
    std::string contract;
    double weighted{}, volume{};
};

struct Performance {
    int trades{}, wins{}, currentLosses{}, worstLosses{};
    double net{}, fees{}, peak{}, drawdown{};
    std::string peakAt, drawdownFrom, drawdownThrough;

    void record(double pnl, double commission, const std::string& closedAt) {
        ++trades;
        if (pnl > 0) ++wins;
        currentLosses = pnl < 0 ? currentLosses + 1 : 0;
        worstLosses = std::max(worstLosses, currentLosses);
        net += pnl;
        fees += commission;
        if (net >= peak) {
            peak = net;
            peakAt = closedAt;
        }
        if (peak - net > drawdown) {
            drawdown = peak - net;
            drawdownFrom = peakAt;
            drawdownThrough = closedAt;
        }
    }
};

class Simulation {
    Settings settings;
    risk::Manager risk;
    config::AssetRegistry assets = config::loadDefaultRegistry();
    Performance results;
    std::optional<sys_days> session;
    std::optional<sys_seconds> lastMinute;
    std::map<std::string, Vwap> vwaps;
    std::optional<Setup> pending, position;
    double fill{}, lastMark{};
    std::string filledInBar;
    std::string firstBar, latestBar;
    std::set<std::string> sources;
    int frames{};

    static int direction(const Setup& s) { return s.signal.side == strategy::SignalSide::Long ? 1 : -1; }

    double sizeBudget() const {
        return std::min(settings.riskPerTrade, settings.limits.maxDailyLossUSD + risk.dailyLossUSD());
    }

    void enter(const Frame& f, json& events) {
        if (!pending) return;
        const auto order = *pending;
        pending.reset();
        const auto bar = f.bars.find(order.symbol);
        if (bar == f.bars.end() || bar->second.contract != order.contract ||
            f.end != *lastMinute + minutes{1} || !bar->second.volume) {
            events.push_back({{"event","expired"},{"id",order.id},{"reason","next contract bar unavailable"}});
            return;
        }
        const auto& spec = config::specFor(assets, order.symbol);
        const auto& signal = order.signal;
        const int sign = direction(order);
        fill = bar->second.open + sign * settings.slippage * spec.tickSize;
        const double stopTicks = sign * (fill - signal.stop) / spec.tickSize;
        const auto size = risk.sizePosition(spec, settings.equity + results.net, sizeBudget(), stopTicks,
                                             2 * settings.fee + settings.slippage * spec.tickValue);
        if (!size.ok || sign * (signal.target - fill) <= 0 ||
            sign * (bar->second.open - signal.stop) <= 0 ||
            !config::sessionFilter(spec, f.end - minutes{1}).isTradable) {
            events.push_back({{"event","expired"},{"id",order.id},{"reason","opening price, session or risk budget invalidated entry"}});
            return;
        }
        position = order;
        position->signal.contracts = std::min(size.contracts, signal.contracts);
        filledInBar = f.stamp;
        events.push_back({{"event","paper_fill"},{"id",order.id},{"price",fill},{"contracts",position->signal.contracts}});
    }

    void manage(const Frame& f, json& events) {
        if (!position) return;
        const auto& p = *position;
        const auto& b = f.bars.at(p.symbol);
        lastMark = b.close;
        const auto& spec = config::specFor(assets, p.symbol);
        const int sign = direction(p);
        const auto& s = p.signal;
        const double adverse = sign * settings.slippage * spec.tickSize;
        const bool stopHit = sign > 0 ? b.low <= s.stop : b.high >= s.stop;
        const bool targetHit = sign > 0 ? b.high >= s.target : b.low <= s.target;
        double exit;
        std::string reason;
        if (sign * (b.open - s.stop) <= 0) {
            exit = b.open - adverse;
            reason = "gap through stop";
        } else if (sign * (b.open - s.target) >= 0) {
            exit = s.target;
            reason = "target at open";
        } else if (stopHit) {
            exit = s.stop - adverse;
            reason = "stop";
        } else if (targetHit) {
            exit = s.target;
            reason = "target";
        } else if (b.last || !config::sessionFilter(spec, f.end).isTradable) {
            exit = b.close - adverse;
            reason = "session close";
        } else {
            return;
        }
        exit = std::round(exit * 100) / 100; // MNQ and MGC tick sizes have at most two decimals
        const double gross = std::round(sign * (exit - fill) / spec.tickSize) * spec.tickValue * s.contracts;
        const double fees = 2 * settings.fee * s.contracts;
        const double net = std::round((gross - fees) * 100) / 100;
        risk.recordTrade(net);
        results.record(net, fees, f.stamp);
        events.push_back({{"event","paper_exit"},{"id",p.id},{"symbol",p.symbol},{"contract",p.contract},
                          {"contracts",s.contracts},{"entry",fill},{"entry_bar_end",filledInBar},{"exit",exit},
                          {"reason",reason},{"gross_usd",gross},{"fees_usd",fees},{"net_usd",net}});
        position.reset();
    }

    void evaluate(const Frame& f, Bar& b, json& events) {
        const auto& spec = config::specFor(assets, b.symbol);
        if (!config::sessionFilter(spec, f.end - minutes{1}).isTradable) return;
        auto& vwap = vwaps[b.symbol];
        if (vwap.contract != b.contract) vwap = Vwap{b.contract};
        vwap.weighted += (b.high + b.low + b.close) / 3 * b.volume;
        vwap.volume += b.volume;
        if (!b.volume || b.last || !config::sessionFilter(spec, f.end).isTradable || position || pending) return;
        if (!risk.checkDailyLoss().pass || !risk.checkTradeCount().pass) return;
        if (!b.filter.result) {
            events.push_back({{"event","veto"},{"symbol",b.symbol},{"reason","no current regime assessment"}});
            return;
        }
        strategy::MarketData md{};
        md.symbol = b.symbol;
        md.currentPrice = md.close = b.close;
        md.vwap = vwap.weighted / vwap.volume;
        md.accountEquityUSD = settings.equity + results.net;
        md.riskPerTradeUSD = sizeBudget();
        md.costsPerContractUSD = 2 * (settings.fee + settings.slippage * spec.tickValue);
        strategy::Engine engine(spec, b.filter, risk);
        const auto& filter = *b.filter.result;
        std::string reason;
        auto signal = engine.evaluate(md, &reason);
        if (!signal) {
            events.push_back({{"event","veto"},{"symbol",b.symbol},{"reason",reason},
                              {"model",b.filter.model},{"risk_level",riskLevelToString(filter.riskLevel)},
                              {"bias",biasToString(filter.bias)}});
            return;
        }
        signal->contracts = std::min(settings.maxContracts, signal->contracts);
        const std::string id = f.stamp + "/" + b.symbol + "/" + b.contract;
        pending = Setup{b.symbol, b.contract, id, *signal};
        const std::string action = signal->side == strategy::SignalSide::Long ? "BUY" : "SELL";
        std::ostringstream price;
        price << std::fixed << std::setprecision(2) << signal->entry;
        std::ostringstream thesis;
        thesis << signal->reason << ". Stop " << std::fixed << std::setprecision(2)
               << signal->stop << ", target " << signal->target << '.';
        events.push_back({{"event","alert"},{"id",id},{"symbol",b.symbol},{"contract",b.contract},{"source",b.source},
                          {"side",action},
                          {"trigger",signal->reason},{"vwap",md.vwap},{"entry_reference",signal->entry},
                          {"stop",signal->stop},{"target",signal->target},{"contracts",signal->contracts},
                          {"regime",regimeToString(filter.regime)},{"bias",biasToString(filter.bias)},
                          {"risk_level",riskLevelToString(filter.riskLevel)},{"model",b.filter.model},
                          {"assessment_available_at",b.filter.availableAt},{"human_review_required",true},
                          {"review_plan",{{"instrument_id",b.contract},{"side",action},{"quantity",signal->contracts},
                                          {"price",price.str()},{"timestamp",f.stamp},{"thesis",thesis.str()},
                                          {"evidence",b.source + " | " + id},{"human_approval",false}}}});
    }

public:
    explicit Simulation(Settings options) : settings(options), risk(options.limits) {}

    json process(const json& row, bool paper) {
        auto f = readFrame(row, assets);
        require(!paper || f.end <= system_clock::now(), "paper bar has not closed");
        require(!lastMinute || f.end > *lastMinute, "minutes must be unique and chronological");
        const auto day = config::futuresSessionDate(f.end - minutes{1});
        if (position) {
            const auto it = f.bars.find(position->symbol);
            require(day == session && f.end == *lastMinute + minutes{1} && it != f.bars.end() &&
                    it->second.contract == position->contract && it->second.volume > 0,
                    "open paper position requires contiguous traded bars for its contract through exit");
        }
        json events = json::array();
        if (session != day) {
            risk.resetSession();
            vwaps.clear();
            if (pending) events.push_back({{"event","expired"},{"id",pending->id},{"reason","new session"}});
            pending.reset();
            session = day;
        }
        if (!lastMinute) {
            firstBar = f.stamp;
            results.peakAt = firstBar;
        }
        latestBar = f.stamp;
        enter(f, events);
        manage(f, events);
        for (auto& [symbol, bar] : f.bars) {
            sources.insert(bar.source);
            evaluate(f, bar, events);
        }
        lastMinute = f.end;
        ++frames;
        return {{"closed_at",f.stamp},{"events",events}};
    }

    json report() const {
        json open = nullptr;
        if (position) {
            const auto& spec = config::specFor(assets, position->symbol);
            const double pnl = direction(*position) * (lastMark - fill) / spec.tickSize * spec.tickValue;
            open = {{"id",position->id},{"entry",fill},{"last_close",lastMark},{"contracts",position->signal.contracts},
                    {"unrealized_usd_before_fees",pnl * position->signal.contracts}};
        }
        return {{"frames",frames},{"first_bar",firstBar},{"last_bar",latestBar},{"sources",sources},
                {"closed_trades",results.trades},{"winning_trades",results.wins},
                {"net_realized_usd",results.net},{"commissions_usd",results.fees},
                {"max_closed_trade_drawdown_usd",results.drawdown},{"longest_losing_streak",results.worstLosses},
                {"drawdown_period",results.drawdown == 0 ? json(nullptr) :
                    json{{"from",results.drawdownFrom},{"through",results.drawdownThrough}}},
                {"session_net_usd",risk.dailyLossUSD()},{"session_trades_closed",risk.tradesTaken()},
                {"daily_loss_paused",risk.killSwitchArmed()},{"open_position",open},
                {"pending_alert",pending ? json(pending->id) : json(nullptr)},
                {"assumptions",{{"fee_per_side_usd",settings.fee},{"slippage_ticks",settings.slippage},
                                {"max_contracts",settings.maxContracts},{"risk_per_trade_usd",settings.riskPerTrade},
                                {"daily_loss_limit_usd",settings.limits.maxDailyLossUSD},
                                {"trades_per_session",settings.limits.maxTradesPerSession},{"starting_equity_usd",settings.equity}}},
                {"research_only",true},{"autonomous_execution",false}};
    }
};
} // namespace

int runResearch(int argc, char** argv, std::istream& input, std::ostream& output, std::ostream& errors) {
    std::string source = "options";
    size_t lineNo = 0;
    try {
        const std::string mode = argv[1];
        Settings settings;
        std::string inputFile, historyFile;
        std::optional<sys_days> fromDate, throughDate;
        bool summaryOnly = false;
        for (int i = 2; i < argc; ++i) {
            const std::string key = argv[i];
            if (key == "--help") {
                output << "mnq-robot replay|paper [--input FILE] [--fee-per-side USD] [--slippage-ticks N]\n"
                       << "    [--risk-per-trade USD] [--max-contracts N] [--equity USD]\n"
                       << "    [--from-date YYYY-MM-DD] [--through-date YYYY-MM-DD] [--summary-only] (replay)\n"
                       << "    [--resume FILE (paper only)]\nReads one closed minute per JSON line. Default input is stdin.\n";
                return 0;
            }
            if (key == "--summary-only" && mode == "replay") {
                summaryOnly = true;
                continue;
            }
            require(i + 1 < argc, "missing value for " + key);
            const std::string value = argv[++i];
            if (key == "--input") inputFile = value;
            else if (key == "--resume" && mode == "paper") historyFile = value;
            else if ((key == "--from-date" || key == "--through-date") && mode == "replay") {
                auto& bound = key == "--from-date" ? fromDate : throughDate;
                bound = floor<days>(utc(value + "T00:00:00Z"));
            }
            else {
                const auto n = json::parse(value);
                if (key == "--fee-per-side") settings.fee = number(n, "fee", 0, 1000);
                else if (key == "--risk-per-trade") settings.riskPerTrade = number(n, "risk budget", 0.01, 1e8);
                else if (key == "--equity") settings.equity = number(n, "starting equity", 0.01, 1e12);
                else if (key == "--max-contracts" || key == "--slippage-ticks") {
                    require(n.is_number_integer(), key + " requires an integer");
                    if (key == "--max-contracts") settings.maxContracts = static_cast<int>(number(n, "contracts", 1, 10000));
                    else settings.slippage = static_cast<int>(number(n, "slippage ticks", 0, 1000));
                } else throw std::invalid_argument("unknown option " + key);
            }
        }

        require(!fromDate || !throughDate || *fromDate <= *throughDate, "inverted date range");
        Simulation sim(settings);
        const auto consume = [&](std::istream& stream, bool emit) {
            std::string line;
            lineNo = 0;
            while (std::getline(stream, line)) {
                ++lineNo;
                if (line.empty()) continue;
                const auto frame = json::parse(line);
                if (fromDate || throughDate) {
                    const auto day = floor<days>(utc(frame.at("closed_at").get<std::string>()));
                    if ((fromDate && day < *fromDate) || (throughDate && day > *throughDate)) continue;
                }
                auto record = sim.process(frame, mode == "paper");
                if (emit && !summaryOnly) {
                    record["mode"] = mode;
                    if (mode == "paper") record["report"] = sim.report();
                    output << record.dump() << '\n';
                    if (mode == "paper") output.flush();
                }
            }
            require(stream.eof(), "bar input read failed");
        };
        const auto readFile = [&](const std::string& file, bool emit) {
            source = file;
            lineNo = 0;
            std::ifstream stream(file);
            require(stream.is_open(), "cannot open input");
            consume(stream, emit);
        };
        if (!historyFile.empty()) readFile(historyFile, false);
        if (inputFile.empty()) {
            source = "stdin";
            consume(input, true);
        } else {
            readFile(inputFile, true);
        }
        auto report = sim.report();
        require(report.at("frames") != 0, "no bars supplied");
        output << json{{"mode",mode},{"report",report}}.dump() << '\n';
        return 0;
    } catch (const std::exception& error) {
        errors << source << ':' << lineNo << ": " << error.what() << '\n';
        return 2;
    }
}
