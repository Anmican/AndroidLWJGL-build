cmake_minimum_required(VERSION 3.22)
project(AndroidLWJGL LANGUAGES C CXX ASM)

if(NOT ANDROID OR NOT ANDROID_ABI STREQUAL "arm64-v8a")
    message(FATAL_ERROR "Use the Android NDK toolchain with ANDROID_ABI=arm64-v8a")
endif()
set(CMAKE_C_STANDARD 11)
set(CMAKE_CXX_STANDARD 17)
set(CMAKE_POSITION_INDEPENDENT_CODE ON)
set(CMAKE_SHARED_LINKER_FLAGS "${CMAKE_SHARED_LINKER_FLAGS} -Wl,-z,max-page-size=16384 -Wl,--no-undefined")

add_custom_target(android_natives)

function(install_native target filename)
    set_target_properties(${target} PROPERTIES
        OUTPUT_NAME "${filename}" PREFIX "" SUFFIX "" VERSION "" SOVERSION "")
    add_dependencies(android_natives ${target})
    install(TARGETS ${target} LIBRARY DESTINATION "${ANDROID_ABI}${ARGV2}" COMPONENT android_natives)
endfunction()

function(add_native_project project_name filename)
    set(BUILD_SHARED_LIBS ON CACHE BOOL "" FORCE)
    include("cmake/${project_name}.cmake")
    install_native(${native_target} "${filename}")
endfunction()

# Record only dependencies used by this configuration for the runtime ZIP.
file(WRITE "${CMAKE_BINARY_DIR}/license-dependencies.txt" "")
function(dependency_source output name)
    set(${output} "${SOURCES}/${name}" PARENT_SCOPE)
    file(APPEND "${CMAKE_BINARY_DIR}/license-dependencies.txt" "${name}\n")
endfunction()

include(cmake/lwjgl.cmake)
foreach(binding IN LISTS JNI_TARGETS)
    string(REPLACE ":" ";" args "${binding}")
    add_lwjgl_binding(${args})
endforeach()
foreach(project_spec IN LISTS NATIVE_PROJECTS)
    string(REPLACE ":" ";" args "${project_spec}")
    add_native_project(${args})
endforeach()
