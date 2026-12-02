#include "nlee/box64_controller.h"

#include <map>
#include <set>
#include <sstream>

namespace nlee {
namespace {
using AllowedValues = std::vector<std::string>;
const std::map<std::string, AllowedValues>& supported_options() {
  static const std::map<std::string, AllowedValues> options{
      {"BOX64_DYNAREC_SAFEFLAGS", {"0", "1", "2"}},
      {"BOX64_DYNAREC_FASTNAN", {"0", "1"}},
      {"BOX64_DYNAREC_FASTROUND", {"0", "1", "2"}},
      {"BOX64_DYNAREC_X87DOUBLE", {"0", "1"}},
      {"BOX64_DYNAREC_BIGBLOCK", {"0", "1", "2", "3"}},
      {"BOX64_DYNAREC_STRONGMEM", {"0", "1", "2", "3"}},
      {"BOX64_DYNAREC_FORWARD", {"0", "128", "256", "512", "1024"}},
      {"BOX64_DYNAREC_CALLRET", {"0", "1"}},
      {"BOX64_DYNAREC_WAIT", {"0", "1"}},
      {"BOX64_DYNAREC_NATIVEFLAGS", {"0", "1"}},
      {"BOX64_DYNAREC_WEAKBARRIER", {"0", "1", "2"}},
  };
  return options;
}
}  // namespace

const char* target_box64_version() { return "0.4.4"; }
Box64ValidationResult validate_box64_runtime_version(const std::string& detected_version) {
  if (detected_version.empty()) return {false, "Box64 runtime version is unknown"};
  if (detected_version != target_box64_version())
    return {false, "Unsupported Box64 runtime version: " + detected_version};
  return {true, "Box64 runtime version accepted"};
}
const char* target_winlator_app_commit() { return "a030f552f452158a2db64fdb32b490fa19c0b48d"; }

std::vector<Box64Option> make_box64_options(const ExecutionProfile& profile) {
  if (!validate_profile(profile).valid) return {};
  switch (profile.cpu_policy) {
    case CpuPolicy::Conservative:
      return {{"BOX64_DYNAREC_SAFEFLAGS","2"},{"BOX64_DYNAREC_FASTNAN","0"},{"BOX64_DYNAREC_FASTROUND","0"},{"BOX64_DYNAREC_X87DOUBLE","1"},{"BOX64_DYNAREC_BIGBLOCK","1"},{"BOX64_DYNAREC_STRONGMEM","1"},{"BOX64_DYNAREC_FORWARD","128"},{"BOX64_DYNAREC_CALLRET","0"},{"BOX64_DYNAREC_WAIT","1"},{"BOX64_DYNAREC_NATIVEFLAGS","0"},{"BOX64_DYNAREC_WEAKBARRIER","1"}};
    case CpuPolicy::Balanced:
      return {{"BOX64_DYNAREC_SAFEFLAGS","2"},{"BOX64_DYNAREC_FASTNAN","1"},{"BOX64_DYNAREC_FASTROUND","0"},{"BOX64_DYNAREC_X87DOUBLE","1"},{"BOX64_DYNAREC_BIGBLOCK","2"},{"BOX64_DYNAREC_STRONGMEM","0"},{"BOX64_DYNAREC_FORWARD","128"},{"BOX64_DYNAREC_CALLRET","0"},{"BOX64_DYNAREC_WAIT","1"},{"BOX64_DYNAREC_NATIVEFLAGS","0"},{"BOX64_DYNAREC_WEAKBARRIER","2"}};
    case CpuPolicy::Performance:
      return {{"BOX64_DYNAREC_SAFEFLAGS","1"},{"BOX64_DYNAREC_FASTNAN","1"},{"BOX64_DYNAREC_FASTROUND","1"},{"BOX64_DYNAREC_X87DOUBLE","0"},{"BOX64_DYNAREC_BIGBLOCK","3"},{"BOX64_DYNAREC_STRONGMEM","0"},{"BOX64_DYNAREC_FORWARD","512"},{"BOX64_DYNAREC_CALLRET","1"},{"BOX64_DYNAREC_WAIT","1"},{"BOX64_DYNAREC_NATIVEFLAGS","1"},{"BOX64_DYNAREC_WEAKBARRIER","2"}};
  }
  return {};
}
Box64ValidationResult validate_box64_options(const std::vector<Box64Option>& options) {
  if (options.empty()) return {false, "No Box64 options supplied"};
  std::set<std::string> seen;
  for (const auto& option : options) {
    const auto found = supported_options().find(option.name);
    if (found == supported_options().end()) return {false, "Unsupported Box64 option: " + option.name};
    if (!seen.insert(option.name).second) return {false, "Duplicate Box64 option: " + option.name};
    bool accepted = false;
    for (const auto& value : found->second) if (value == option.value) { accepted = true; break; }
    if (!accepted) return {false, "Unsupported value for " + option.name + ": " + option.value};
  }
  return {true, "Options accepted for Box64 0.4.4"};
}
std::string serialize_box64_options(const std::vector<Box64Option>& options) {
  if (!validate_box64_options(options).valid) return {};
  std::ostringstream output;
  for (const auto& option : options) {
    if (output.tellp() > 0) output << ' ';
    output << option.name << '=' << option.value;
  }
  return output.str();
}
}  // namespace nlee
