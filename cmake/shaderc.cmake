# glslang/SPIRV-Tools must be static inside shaderc, rather than unpublished
# DT_NEEDED dependencies in the resulting Android package.
set(BUILD_SHARED_LIBS OFF CACHE BOOL "" FORCE)
foreach(setting SKIP_TESTS SKIP_EXAMPLES SKIP_EXECUTABLES SKIP_COPYRIGHT_CHECK SKIP_INSTALL)
    set(SHADERC_${setting} ON CACHE BOOL "" FORCE)
endforeach()
set(ASCIIDOCTOR_EXE OFF)
set(CMAKE_DISABLE_FIND_PACKAGE_BISON ON)
set(SHADERC_ENABLE_WERROR_COMPILE OFF CACHE BOOL "" FORCE)
set(SPIRV_SKIP_EXECUTABLES ON CACHE BOOL "" FORCE)
set(ENABLE_GLSLANG_BINARIES OFF CACHE BOOL "" FORCE)

# Use the pinned dependency trees directly, including on existing CMake caches.
dependency_source(SHADERC_GLSLANG_DIR glslang)
set(SHADERC_GLSLANG_DIR "${SHADERC_GLSLANG_DIR}" CACHE STRING "" FORCE)
dependency_source(SHADERC_SPIRV_TOOLS_DIR spirv-tools)
set(SHADERC_SPIRV_TOOLS_DIR "${SHADERC_SPIRV_TOOLS_DIR}" CACHE STRING "" FORCE)
dependency_source(SHADERC_SPIRV_HEADERS_DIR spirv-headers)
set(SHADERC_SPIRV_HEADERS_DIR "${SHADERC_SPIRV_HEADERS_DIR}" CACHE STRING "" FORCE)
add_subdirectory("${SOURCES}/shaderc" shaderc EXCLUDE_FROM_ALL)
set(native_target shaderc_shared)
