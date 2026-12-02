#pragma once
#include "nlee/execution_profile.h"
#include <string>
#include <vector>
namespace nlee {
struct Box64Option { std::string name; std::string value; };
struct Box64ValidationResult { bool valid{false}; std::string reason; };
const char* target_box64_version();
Box64ValidationResult validate_box64_runtime_version(const std::string& detected_version);
const char* target_winlator_app_commit();
std::vector<Box64Option> make_box64_options(const ExecutionProfile& profile);
Box64ValidationResult validate_box64_options(const std::vector<Box64Option>& options);
std::string serialize_box64_options(const std::vector<Box64Option>& options);
}  // namespace nlee
