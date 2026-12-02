#pragma once
#include <cstdint>
#include <string>
namespace nlee {
enum class CpuPolicy : std::uint8_t { Conservative = 0, Balanced = 1, Performance = 2 };
struct ExecutionProfile {
  CpuPolicy cpu_policy{CpuPolicy::Conservative};
  std::uint32_t target_fps{30};
  bool collect_telemetry{true};
};
struct ValidationResult { bool valid{false}; std::string reason; };
ValidationResult validate_profile(const ExecutionProfile& profile);
}  // namespace nlee
