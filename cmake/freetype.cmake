# FreeType: self-contained font rasterizer; optional compression/shaping libraries
# are not required by Minecraft's FreeType calls.
foreach(dependency ZLIB BZIP2 PNG HARFBUZZ BROTLI)
    set(FT_DISABLE_${dependency} ON CACHE BOOL "" FORCE)
endforeach()
set(SKIP_INSTALL_ALL ON)
add_subdirectory("${SOURCES}/freetype" freetype EXCLUDE_FROM_ALL)
set(native_target freetype)
