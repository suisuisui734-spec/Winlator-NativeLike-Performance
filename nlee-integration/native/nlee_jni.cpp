#include <jni.h>
#include "nlee/box64_controller.h"
#include "nlee/execution_profile.h"
#include <string>
#include <vector>
namespace {
nlee::CpuPolicy policy_from_int(jint value, bool* valid) {
  switch (value) {
    case 0: *valid = true; return nlee::CpuPolicy::Conservative;
    case 1: *valid = true; return nlee::CpuPolicy::Balanced;
    case 2: *valid = true; return nlee::CpuPolicy::Performance;
    default: *valid = false; return nlee::CpuPolicy::Conservative;
  }
}
}
extern "C" JNIEXPORT jstring JNICALL
Java_com_winlator_nlee_NleeNativeBridge_nativeBuildEnvironment(
    JNIEnv* env, jclass, jstring detected_version, jint policy_value) {
  if (detected_version == nullptr) return nullptr;
  const char* chars = env->GetStringUTFChars(detected_version, nullptr);
  if (chars == nullptr) return nullptr;
  const std::string version(chars);
  env->ReleaseStringUTFChars(detected_version, chars);
  if (!nlee::validate_box64_runtime_version(version).valid) return nullptr;
  bool policy_valid = false;
  nlee::ExecutionProfile profile;
  profile.cpu_policy = policy_from_int(policy_value, &policy_valid);
  profile.target_fps = 60;
  if (!policy_valid || !nlee::validate_profile(profile).valid) return nullptr;
  const std::vector<nlee::Box64Option> options = nlee::make_box64_options(profile);
  if (!nlee::validate_box64_options(options).valid) return nullptr;
  std::string result;
  for (const auto& option : options) {
    if (!result.empty()) result.push_back('\n');
    result += option.name + "=" + option.value;
  }
  return env->NewStringUTF(result.c_str());
}
