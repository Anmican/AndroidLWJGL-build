# AndroidLWJGL-build

为 Android `arm64-v8a`（API 29 及以上）交叉编译 LWJGL JNI 绑定和第三方原生库。游戏沿用原版 LWJGL Java JAR，宿主应用提供 `libc++_shared.so`。

完整构建包含 Core、OpenGL、STB、TinyFD、VMA、FreeType、OpenAL Soft、shaderc 和 SPIRV-Cross。GLFW、SDL、jemalloc 和 jtracy 不在本项目的构建范围内。

## 快速构建

需要 Python 3.12 或更高版本、Git、Android NDK、CMake 和 Ninja。以下命令使用与 CI 相同的 Android 工具链，假设已安装 Android SDK 命令行工具并设置 `ANDROID_HOME`。

```sh
sdkmanager "ndk;28.2.13676358" "cmake;3.22.1"
export ANDROID_NDK_HOME="$ANDROID_HOME/ndk/28.2.13676358"
python build.py
```

也可以用 `--ndk` 和 `--sdk` 直接指定 NDK 和 SDK 目录。首次构建会下载并校验源码、应用补丁，再通过 CMake 和 Ninja 编译。打包前会检查 ELF 架构、16 KiB 加载段对齐和动态依赖。

### 构建产物

完整构建输出到 `dist/`。

| 文件 | 内容 |
|---|---|
| `lwjgl-android-arm64.zip` | 运行时原生库、分发清单和第三方许可文件 |
| `manifest.json` | 与运行时 ZIP 内相同的清单，包含兼容版本、库路径、大小和 SHA-256 |
| `lwjgl-sources.zip` | 上游源码归档、构建脚本、清单、补丁和许可文件 |
| `SHA256SUMS` | 上述三个文件的 SHA-256 校验值 |

### 局部构建

```sh
# 构建所有版本的 Core
python build.py --only core

# 只构建适用于 LWJGL 3.3.1 的 Core 和 OpenGL
python build.py --only core --only opengl --for-version 3.3.1
```

`--only` 可重复指定，组件名取自 [build-manifest.json](build-manifest.json) 中的 `bindings` 和 `libraries`。选取部分目标时，构建仍会准备全部锁定源码，只编译选中的目标及其依赖。结果写入 `build/partial/`，不生成源码包，也不改动 `dist/`。

### 离线构建

```sh
# 联网准备源码和补丁，无需编译
python build.py --fetch-only

# 使用已缓存的源码归档
python build.py --offline
```

`.cache/` 只保存通过 SHA-256 校验的原始源码归档。保留该目录即可在清理 `build/` 后离线重建。

从 `lwjgl-sources.zip` 重建时，先解压源码包，将 `sources/` 中的归档放入 `build-recipe/.cache/`，再进入 `build-recipe/` 执行 `python build.py --offline`。

## 选择原生库

分发清单使用 `schemaVersion: 2`。同一 Maven 坐标可以有多个原生版本，库文件按 `arm64-v8a/<组件>/<原生版本>/<文件名>` 分目录存放。仅支持 schema 1 的导入器无法直接使用此包。

运行时按 Java 依赖的 Maven 坐标匹配分发清单中的 `artifact`，再检查 Java 版本是否在 `compatibleVersions` 中。通过 `path` 读取对应 SO，并按 `sha256` 校验。清单中的 `version` 表示原生源码版本。

例如，使用 LWJGL 3.3.1 的游戏需要 3.3.1 的 Core 和 OpenGL，但可以使用从 3.3.3 源码编译的 STB 和 TinyFD。

| 组件 | 原生源码版本 | 兼容的 Java 绑定版本 |
|---|---|---|
| Core、OpenGL | 3.3.1 | 3.3.1 |
| Core、OpenGL | 3.3.3 | 3.3.3 |
| STB、TinyFD | 3.3.3 | 3.3.1、3.3.3 |
| Core、OpenGL、STB、VMA | 3.4.3 | 3.4.3、3.4.3-mojang |
| FreeType | 2.15.0 | 3.3.3、3.4.3、3.4.3-mojang-2.15.0 |
| OpenAL Soft | 1.25.2 | 3.3.1、3.3.3、3.4.3、3.4.3-mojang |
| shaderc | 2026.3 | 3.4.3、3.4.3-mojang |
| SPIRV-Cross | 1.4.341.0 | 3.4.3、3.4.3-mojang |

`--for-version` 精确匹配单个 Java 绑定版本。例如，`--for-version 3.4.3-mojang` 不会选中版本为 `3.4.3-mojang-2.15.0` 的 FreeType 绑定。

## 维护构建配置

### 源码和补丁

[sources.lock.json](sources.lock.json) 锁定上游仓库、Git 引用、源码归档 SHA-256 和补丁顺序。每个键对应 `build/sources/` 下的一个目录，例如 `lwjgl3.3.3` 对应 `build/sources/lwjgl3.3.3/`。

[patches/](patches/) 按上游项目存放 Git 补丁。LWJGL 共用补丁放在 `patches/lwjgl/`，版本专用补丁放在 `patches/lwjgl/<版本号>/`。各目录独立编号，应用顺序由锁文件中的 `patches` 列表决定。归档或补丁内容变化后，构建脚本会重新解压对应源码并应用补丁。

### 组件和编译规则

[build-manifest.json](build-manifest.json) 为每个组件声明显示名称 `name`、Maven 坐标 `artifact` 和输出文件名 `filename`。同一坐标和 Java 版本只能匹配一个原生实现。

- **`bindings`** 以 LWJGL 模块名为键。`variants` 将锁文件中的源码名映射到兼容的 Java 版本列表。[lwjgl.cmake](cmake/lwjgl.cmake) 编译上游生成的 JNI 源码，Core 静态链接 [libffi](cmake/libffi.cmake)。
- **`libraries`** 以第三方项目名为键。`compatibleVersions` 列出兼容的 Java 版本。例如 `openal` 使用 `build/sources/openal/` 中的源码，由 [openal.cmake](cmake/openal.cmake) 配置上游项目。

[build.py](build.py) 解析清单并将所选目标传给 [CMake](CMakeLists.txt)。各项目的编译脚本负责链接依赖，并通过 `dependency_source` 记录需要随包分发许可文件的额外源码。CMake 在 `build/cmake/` 中构建，将原生库安装到 `build/install/` 供打包使用。

## 持续集成与发布

[GitHub Actions](.github/workflows/build.yml) 在推送到 `main`、提交 PR 或推送匹配规则的标签时执行相同的完整构建，并上传 `dist/`。源码缓存键取自 `sources.lock.json` 的摘要。

推送匹配规则的标签（例如 `2026.12.28` 或 `2026.12.28.1`）后，发布任务下载本次构建产物，校验 `SHA256SUMS` 并创建 GitHub Release。标签只用于发布，不写入分发清单或压缩包。

第三方项目及许可见 [THIRD-PARTY.md](THIRD-PARTY.md)。
