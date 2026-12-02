add_library(nlee_core STATIC
    src/execution_profile.cpp
    src/box64_controller.cpp
)
target_include_directories(nlee_core PUBLIC ${CMAKE_CURRENT_SOURCE_DIR}/include)
target_compile_features(nlee_core PUBLIC cxx_std_17)

add_library(nlee_jni SHARED nlee_jni.cpp)
target_link_libraries(nlee_jni PRIVATE nlee_core)
target_compile_features(nlee_jni PRIVATE cxx_std_17)
if(MSVC)
    target_compile_options(nlee_core PRIVATE /W4 /WX)
    target_compile_options(nlee_jni PRIVATE /W4 /WX)
else()
    target_compile_options(nlee_core PRIVATE -Wall -Wextra -Wpedantic -Werror)
    target_compile_options(nlee_jni PRIVATE -Wall -Wextra -Wpedantic -Werror)
endif()
