#include "trading/risk/Manager.hpp"
#include <algorithm>
#include <cmath>
#include <limits>

namespace trading::risk {

Manager::Manager(const RiskLimits& limits) : limits_(limits) {}

RiskCheck Manager::checkDailyLoss() const {
    RiskCheck check{};
    if (killSwitchArmed_) {
        check.pass = false;
        check.reason = "kill switch armed";
        return check;
    }
    if (dailyLossUSD_ <= -limits_.maxDailyLossUSD) {
        check.pass = false;
        check.reason = "max daily loss reached";
        return check;
    }
    check.pass = true;
    check.reason = "daily loss within limit";
    return check;
}

RiskCheck Manager::checkProjectedLoss(double projectedPnLUSD) const {
    RiskCheck check{};
    if (killSwitchArmed_) {
        check.pass = false;
        check.reason = "kill switch armed";
        return check;
    }
    if (dailyLossUSD_ + projectedPnLUSD <= -limits_.maxDailyLossUSD) {
        check.pass = false;
        check.reason = "projected loss would exceed daily limit";
        return check;
    }
    check.pass = true;
    check.reason = "projected loss within limit";
    return check;
}

RiskCheck Manager::checkTradeCount() const {
    RiskCheck check{};
    if (killSwitchArmed_) {
        check.pass = false;
        check.reason = "kill switch armed";
        return check;
    }
    if (tradesTaken_ >= limits_.maxTradesPerSession) {
        check.pass = false;
        check.reason = "max trades per session reached";
        return check;
    }
    check.pass = true;
    check.reason = "trade count within limit";
    return check;
}

PositionSizeResult Manager::sizePosition(
    const config::AssetSpec& spec,
    double accountEquityUSD,
    double riskPerTradeUSD,
    double stopTicks,
    double costsPerContractUSD) const {

    PositionSizeResult result{};
    if (!std::isfinite(spec.tickSize) || !std::isfinite(spec.tickValue) || !std::isfinite(spec.marginLimit) ||
        spec.tickSize <= 0.0 || spec.tickValue <= 0.0 || spec.marginLimit <= 0.0) {
        result.ok = false;
        result.reason = "invalid asset spec";
        return result;
    }
    if (killSwitchArmed_) {
        result.ok = false;
        result.reason = "kill switch armed";
        return result;
    }

    if (!std::isfinite(riskPerTradeUSD) || riskPerTradeUSD <= 0 ||
        !std::isfinite(accountEquityUSD) || accountEquityUSD <= 0 ||
        !std::isfinite(stopTicks) || stopTicks <= 0 ||
        !std::isfinite(costsPerContractUSD) || costsPerContractUSD < 0) {
        result.reason = "invalid position budget or stop";
        return result;
    }
    const double riskPerContract = stopTicks * spec.tickValue + costsPerContractUSD;
    const double capacity = std::min(riskPerTradeUSD / riskPerContract, accountEquityUSD / spec.marginLimit);
    if (!std::isfinite(capacity) || capacity < 1) {
        result.reason = "one contract exceeds the risk or margin budget";
        return result;
    }
    const int contracts = static_cast<int>(std::min(capacity, double(std::numeric_limits<int>::max())));

    result.contracts = contracts;
    result.notionalUSD = contracts * spec.marginLimit;
    result.ok = true;
    result.reason = "position sized";
    return result;
}

void Manager::recordTrade(double pnlUSD) {
    dailyLossUSD_ += pnlUSD;
    ++tradesTaken_;
    if (dailyLossUSD_ <= -limits_.maxDailyLossUSD) {
        armKillSwitch();
    }
}

void Manager::resetSession() {
    dailyLossUSD_ = 0.0;
    tradesTaken_ = 0;
    disarmKillSwitch();
}

bool Manager::killSwitchArmed() const { return killSwitchArmed_; }
void Manager::armKillSwitch() { killSwitchArmed_ = true; }
void Manager::disarmKillSwitch() { killSwitchArmed_ = false; }

double Manager::dailyLossUSD() const { return dailyLossUSD_; }
int Manager::tradesTaken() const { return tradesTaken_; }

} // namespace trading::risk
