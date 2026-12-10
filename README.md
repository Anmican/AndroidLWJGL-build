# AndroidLWJGL-build

为 AnmicanLauncher 提供 **Android arm64-v8a / API 29+** 的 LWJGL 及其原生后端构建和打包。
仓库只负责构建 LWJGL 原生库与依赖组件；JNA 已拆分为独立的 `AndroidJna-dispatch` 仓库。
本地与 GitHub Actions 共用构建入口，带版本标签的构建将 ZIP 发布到 Release。

## 产物

| 文件 | Maven 坐标 | 源码 |
|---|---|---|
| `liblwjgl.so` | `org.lwjgl:lwjgl` | LWJGL 3.4.3 core；静态包含 libffi 3.8.0 |
| `liblwjgl_opengl.so` | `org.lwjgl:lwjgl-opengl` | LWJGL 3.4.3 OpenGL JNI；排除 Windows WGL |
| `liblwjgl_stb.so` | `org.lwjgl:lwjgl-stb` | LWJGL 3.4.3 生成代码和随附 STB |
| `liblwjgl_vma.so` | `org.lwjgl:lwjgl-vma` | LWJGL 3.4.3 生成代码、随附 VMA 3.4.0 / Vulkan headers |
| `libfreetype.so` | `org.lwjgl:lwjgl-freetype` | FreeType 2.15.0；关闭可选外部压缩库和 HarfBuzz |
| `libopenal.so` | `org.lwjgl:lwjgl-openal` | OpenAL Soft 1.25.2；Android OpenSL ES 后端，内嵌 HRTF |
| `libshaderc.so` | `org.lwjgl:lwjgl-shaderc` | shaderc 2026.3；静态包含 glslang 和 SPIRV-Tools |
| `libspirv-cross-c-shared.so` | `org.lwjgl:lwjgl-spvc` | SPIRV-Cross C API 0.68.0（`vulkan-sdk-1.4.341.0`） |

若产物依赖 `libc++_shared.so`，脚本还会从同一 NDK 复制 `arm64-v8a/libc++_shared.so` 作为运行时依赖（不列入 `manifest.json` 的 `libraries` 列表）。没有额外的动态 `libffi.so`。

不构建 SDL（由 [SDL 官方 Release](https://github.com/libsdl-org/SDL/releases) 单独引入），也不构建 jemalloc / jtracy / GLFW。
游戏侧使用 `-Dorg.lwjgl.system.allocator=system`，不开启 `--tracy`。
原版 26.3 会在启动引导中初始化 OpenGL 绑定，因此保留 `liblwjgl_opengl.so`；这不代表提供桌面 OpenGL 渲染后端。

本项目只产出原生依赖，**不替换/重建 Java JAR，不接入 SDL Activity，不修改启动器，
不决定 APK 打包和运行时加载路径**。

## 配置说明（`build-manifest.json`）

`build-manifest.json` 仅保留版本、源引用与 SHA-256 数据，构建与清单生成逻辑写在 [build.py](build.py)：

- `lwjgl`：记录 LWJGL 主版本号及默认的 `compatibleVersions`（对应游戏 `version.json` 中 `libraries` 声明的版本字符串，例如 `"3.4.3"`、`"3.4.3-mojang"`）。
- `overrides`：针对某个 Maven 坐标覆盖 `compatibleVersions`（例如 FreeType 2.15.0 覆盖 `"3.4.3"` 与 `"3.4.3-mojang-2.15.0"`），也可按需配置可选的 `replaces`（`{"sha256": [...], "reason": "..."}`），用于提示用户移除已淘汰的高危旧库。
- `sources`：记录各上游仓库的 `repo`、`ref`（tag 或 commit）与源码包 `sha256`（以及需要展示版本的第三方库 `version`）。

## 本地构建

需要 Python **3.12+**、CMake **3.22.1+**、Ninja、Android NDK。
本项目的 CI 工具链固定为 NDK **28.2.13676358**、CMake **3.22.1**。

```sh
python build.py --ndk /path/to/android-sdk/ndk/28.2.13676358 --sdk /path/to/android-sdk
```

Windows PowerShell：

```powershell
python build.py --ndk "$env:LOCALAPPDATA/Android/Sdk/ndk/28.2.13676358" --sdk "$env:LOCALAPPDATA/Android/Sdk"
```

也可以设置 `ANDROID_NDK_HOME` 和 `ANDROID_HOME`，直接运行 `python build.py`。若 CMake / Ninja 在 PATH 中，`--sdk` 可省略；内存不足时可用 `--jobs 2`。

只获取/验证源码或离线构建：

```sh
python build.py --fetch-only
python build.py --offline --ndk /path/to/ndk --sdk /path/to/sdk
```

只编译打包单个组件作为局部热更包（例如只升级 FreeType，保留同组内其他组件）：

```sh
python build.py --only freetype --ndk /path/to/ndk --sdk /path/to/sdk
```

## 交换清单与发布

推送 `main` 分支或 PR 只执行构建、检查并上传 Actions artifact；推送带版本号的标签（例如 `3.4.3-android.1`）后自动创建 GitHub Release。

Release 附件：

- `lwjgl-3.4.3-android-arm64.zip`：轻量运行时包，仅包含 `manifest.json`、`arm64-v8a/*.so`（及按需附带的 `libc++_shared.so`）与 `licenses/`。
- `lwjgl-3.4.3-sources.zip`：完整对应源码归档（`sources/`）、构建脚本与配置（`build-recipe/`）以及全量第三方许可证（`licenses/`），满足 LGPL 等开源合规及离线重建需求。
- `manifest.json`：运行时 ZIP 内的标准交换清单副本。
- `SHA256SUMS`：全部发布 ZIP 的 SHA-256 校验文件。

运行时 ZIP 根目录的 `manifest.json` 结构如下（`schemaVersion` 为 `1`）：

```json
{
  "schemaVersion": 1,
  "abi": "arm64-v8a",
  "minAndroidApi": 29,
  "libraries": [
    {
      "name": "FreeType 2.15.0",
      "artifact": "org.lwjgl:lwjgl-freetype",
      "path": "arm64-v8a/libfreetype.so",
      "compatibleVersions": ["3.4.3", "3.4.3-mojang-2.15.0"],
      "size": 807216,
      "sha256": "...",
      "group": {
        "name": "LWJGL",
        "version": "3.4.3"
      }
    }
  ]
}
```

- `compatibleVersions` 表示该 `.so` 适配的 Minecraft `version.json` 中的库版本字符串。
- `group` 用于把同一组库归类展示，同时允许通过导入新包局部替换组内单个组件（如仅热更新 `org.lwjgl:lwjgl-freetype`）。
- 可选字段 `replaces` 仅在确实存在需要淘汰的旧版本哈希时提供；启动器导入时若检测到匹配 `sha256` 的旧库，可提示用户确认删除，防止误切回高危旧版本。

脚本自动检查 AArch64 ELF、至少 16 KiB 的 LOAD 段对齐、动态依赖白名单及关键导出符号；链接使用 `--no-undefined`。

## 构建适配与来源

参考 [AngelAuraMC/lwjgl3](https://github.com/AngelAuraMC/lwjgl3) 的 `wip/rebase_3.4.1` 分支（阅读时 commit `702c2102a2876cdf67d1d57f6819fa2d458217d9`）：
采用 NDK 编译 Linux/POSIX 原生层和静态 libffi 的思路。本项目构建脚本独立实现，直接使用官方 3.4.3 已生成的 JNI 源码，不采用其预编译 SO、Java 补丁或下载 latest 的方式。

第三方源码仍适用各自许可证，见 [THIRD-PARTY.md](THIRD-PARTY.md)。

## 许可说明

本仓库自身的构建脚本与配置采用 [MIT 协议](LICENSE)开源；第三方上游源码及编译产物各自保留其原有许可证，详情见 [THIRD-PARTY.md](THIRD-PARTY.md)。
