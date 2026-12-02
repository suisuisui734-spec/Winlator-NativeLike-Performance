#include "nlee/execution_profile.h"
namespace nlee {
ValidationResult validate_profile(const ExecutionProfile& profile) {
  switch (profile.cpu_policy) {
    case CpuPolicy::Conservative:
    case CpuPolicy::Balanced:
    case CpuPolicy::Performance: break;
    default: return {false, "Unknown CPU policy"};
  }
  if (profile.target_fps != 30 && profile.target_fps != 60 &&
      profile.target_fps != 90 && profile.target_fps != 120)
    return {false, "Target FPS must be 30, 60, 90, or 120"};
  return {true, "Profile accepted"};
}
}  // namespace nlee
