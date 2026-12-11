#pragma once

#include "trading/config/AssetSpec.hpp"

#include <chrono>
#include <string>

namespace trading::config {

struct TradingSession {
    bool isTradable{false};
    std::string sessionName;
    std::string reason;
};

// Common risk day for Nasdaq and gold, rolling at 18:00 New York time.
[[nodiscard]] std::chrono::sys_days futuresSessionDate(std::chrono::system_clock::time_point now);

[[nodiscard]] TradingSession sessionFilter(
    const AssetSpec& spec,
    std::chrono::system_clock::time_point now);

} // namespace trading::config
