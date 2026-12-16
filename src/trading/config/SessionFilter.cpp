#include "trading/config/SessionFilter.hpp"

namespace trading::config {
using namespace std::chrono;

static local_seconds newYorkTime(system_clock::time_point now) {
    static const auto* eastern = locate_zone("America/New_York");
    return eastern->to_local(floor<seconds>(now));
}

sys_days futuresSessionDate(system_clock::time_point now) {
    const auto local = newYorkTime(now);
    const auto date = floor<days>(local);
    return sys_days{date.time_since_epoch()} + days{local - date >= hours{18}};
}

TradingSession sessionFilter(const AssetSpec& spec, system_clock::time_point now) {
    const auto local = newYorkTime(now);
    const auto date = floor<days>(local);
    const auto clock = local - date;
    const weekday day{date};
    bool open = false;
    if (spec.session == "us_regular") {
        open = day != Saturday && day != Sunday &&
               clock >= hours{9} + minutes{30} && clock < hours{16};
    } else if (spec.session == "twenty_four_hour" || spec.session == "overnight") {
        open = (clock < hours{17} && day != Sunday && day != Saturday) ||
               (clock >= hours{18} && day != Friday && day != Saturday);
    }
    return {open, spec.session, open ? "inside trading session" : "outside trading session"};
}

} // namespace trading::config
