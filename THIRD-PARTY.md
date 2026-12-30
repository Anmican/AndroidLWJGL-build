# Third-party sources

[sources.lock.json](sources.lock.json) 是各上游仓库引用和源码包 SHA-256 的唯一来源。
发布中的 `*-sources.zip` 包含对应锁定源码归档，各运行时 ZIP 包含对应组件的许可证 / NOTICE / COPYING / COPYRIGHT 文件。

| Component | Upstream | License |
|---|---|---|
| LWJGL | https://github.com/LWJGL/lwjgl3 | BSD-3-Clause，随附的第三方源码保留各自的许可证。 |
| libffi | https://github.com/libffi/libffi | MIT-style |
| jemalloc | https://github.com/jemalloc/jemalloc | BSD-2-Clause |
| FreeType | https://github.com/freetype/freetype | FreeType License 或 GPLv2；此制品按 FreeType License 分发 |
| OpenAL Soft | https://github.com/kcat/openal-soft | LGPL-2.0-or-later；另有随附依赖的许可 |
| shaderc | https://github.com/google/shaderc | Apache-2.0 |
| glslang | https://github.com/KhronosGroup/glslang | 各文件保留 BSD/MIT/Apache 等上游许可 |
| SPIRV-Tools | https://github.com/KhronosGroup/SPIRV-Tools | Apache-2.0 |
| SPIRV-Headers | https://github.com/KhronosGroup/SPIRV-Headers | MIT 等，见源码许可 |
| SPIRV-Cross | https://github.com/KhronosGroup/SPIRV-Cross | Apache-2.0 或 MIT |

OpenAL Soft 单独作为共享库提供；分发方应保留 LGPL 通知、允许按许可替换/修改，
并通过 `*-sources.zip` 与构建配方提供对应源码。不得将整个二进制包笼统声明为单一 BSD/MIT 许可证。

本仓库提供构建与版本固定，不改变第三方许可。
