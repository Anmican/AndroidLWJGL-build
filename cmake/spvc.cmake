# Only the exported SPIRV-Cross C API is needed. Its GLSL/HLSL/MSL compilers
# remain enabled, matching upstream LWJGL's general-purpose spvc distribution.
set(SPIRV_CROSS_SHARED ON CACHE BOOL "" FORCE)
set(SPIRV_CROSS_STATIC OFF CACHE BOOL "" FORCE)
set(SPIRV_CROSS_CLI OFF CACHE BOOL "" FORCE)
set(SPIRV_CROSS_SKIP_INSTALL ON CACHE BOOL "" FORCE)
set(CMAKE_DISABLE_FIND_PACKAGE_Git ON)
add_subdirectory("${SOURCES}/spvc" spvc EXCLUDE_FROM_ALL)
set(native_target spirv-cross-c-shared)
