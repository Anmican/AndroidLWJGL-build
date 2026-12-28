function(configure_lwjgl_core target root)
    if(NOT TARGET ffi)
        include(cmake/libffi.cmake)
    endif()
    set(uring "${root}/core/src/main/c/linux/liburing")
    file(GLOB core_files CONFIGURE_DEPENDS "${root}/core/src/main/c/*.c"
        "${root}/core/src/generated/c/linux/*.c" "${uring}/*.c")
    target_sources(${target} PRIVATE ${core_files})
    target_compile_definitions(${target} PRIVATE CONFIG_HAVE_MEMFD_CREATE)
    target_include_directories(${target} PRIVATE "${uring}" "${uring}/include")
    target_link_libraries(${target} PRIVATE ffi)
endfunction()

function(add_lwjgl_binding source module filename)
    set(root "${SOURCES}/${source}/modules/lwjgl")
    set(target "${source}_${module}")

    file(GLOB generated CONFIGURE_DEPENDS
        "${root}/${module}/src/generated/c/*.c"
        "${root}/${module}/src/generated/c/*.cpp")
    if(module STREQUAL "opengl")
        list(FILTER generated EXCLUDE REGEX "/org_lwjgl_opengl_WGL[^/]*[.]c$")
    endif()
    add_library(${target} SHARED ${generated})
    target_compile_definitions(${target} PRIVATE LWJGL_LINUX LWJGL_arm64 _GNU_SOURCE)
    target_include_directories(${target} PRIVATE
        "${root}/core/src/main/c" "${root}/core/src/main/c/linux"
        "${root}/${module}/src/main/c")
    target_compile_options(${target} PRIVATE -Wno-nullability-completeness)
    target_link_libraries(${target} PRIVATE dl m)

    if(module STREQUAL "core")
        configure_lwjgl_core(${target} "${root}")
    elseif(module STREQUAL "vma")
        target_include_directories(${target} PRIVATE "${root}/vulkan/src/main/c")
    elseif(module STREQUAL "tinyfd")
        target_sources(${target} PRIVATE "${root}/tinyfd/src/main/c/tinyfiledialogs.c")
    endif()

    # Different LWJGL versions share the same library names.
    set_target_properties(${target} PROPERTIES LIBRARY_OUTPUT_DIRECTORY "${CMAKE_CURRENT_BINARY_DIR}/${source}")
    install_native(${target} "${filename}" "/${source}")
endfunction()
