# AndroidLWJGL-build

为 Android `arm64-v8a`（API 29 及以上）交叉编译 LWJGL JNI 绑定和第三方原生库。JNI 绑定应搭配对应版本的 LWJGL Java JAR，宿主应用提供 `libc++_shared.so`。

完整构建包含 Core、OpenGL、STB、TinyFD、VMA、jemalloc、FreeType、OpenAL Soft、shaderc 和 SPIRV-Cross。GLFW、SDL 和 jtracy 不在本项目的构建范围内。

jemalloc 使用 [CMake](cmake/jemalloc.cmake) 直接编译，Windows 和 Linux 共用 Android ARM64 配置，由 CMake 从上游模板生成头文件。版本号取自 [sources.lock.json](sources.lock.json) 的 `ref`，提交哈希取自校验通过的 GitHub 源码归档。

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
| `lwjgl-android-arm64.zip` | 运行时原生库和第三方许可文件 |
| `lwjgl-sources.zip` | 上游源码归档、构建脚本、清单、补丁和许可文件 |
| `SHA256SUMS` | 上述两个文件的 SHA-256 校验值 |

### 局部构建

```sh
# 构建所有版本的 Core
python build.py --only core

# 只构建适用于 LWJGL 3.3 系列的 Core 和 OpenGL
python build.py --only core --only opengl --series 3.3
```

`--only` 可重复指定，组件名取自 [build-manifest.json](build-manifest.json)。`--series` 限定 JNI 系列，共享库仍参与构建。局部构建输出到 `build/partial/`，不生成源码包，不改动 `dist/`。

### 离线构建

使用 `python build.py --fetch-only` 下载并校验全部源码。保留 `.cache/` 中的原始归档即可在清理 `build/` 后使用 `python build.py --offline` 重建。

## 运行时 ZIP

| 位置 | 内容 |
|---|---|
| `lwjgl/3.3/` | 3.3.3 的 Core、OpenGL、STB、TinyFD |
| `lwjgl/3.4/` | 3.4.3 的 Core、OpenGL、STB、VMA 和 3.4.1 的 TinyFD |
| 根目录 | 各系列共用的第三方原生库 |
| `licenses/` | 随包组件许可和重复文件的出处索引 |

## 维护构建配置

[sources.lock.json](sources.lock.json) 锁定仓库、引用、SHA-256 和补丁顺序。源码解压至 `build/sources/<名称>/`。共享补丁放在 `patches/lwjgl/`，版本专用补丁放在 `patches/lwjgl/<版本号>/`。

[build-manifest.json](build-manifest.json) 中的 `bindings` 指定模块的文件名和源码目录，打包目录由源码标签的主次版本决定。`libraries` 将第三方项目名映射到文件名。Core 静态链接 libffi。

[build.py](build.py) 解析清单并将所选目标传给 [CMake](CMakeLists.txt)。各项目的编译脚本负责链接依赖，并通过 `dependency_source` 记录需要随包分发许可文件的额外源码。CMake 在 `build/cmake/` 中构建，将原生库安装到 `build/install/` 供打包使用。

## 持续集成与发布

[GitHub Actions](.github/workflows/build.yml) 在推送到 `main`、提交 PR 或推送匹配规则的标签时执行相同的完整构建，并上传 `dist/`。源码缓存键取自 `sources.lock.json` 的摘要。

推送匹配规则的标签（例如 `2026.12.28` 或 `2026.12.28.1`）后，发布任务下载本次构建产物，校验 `SHA256SUMS` 并创建 GitHub Release。标签只用于发布，不写入压缩包。

第三方项目及许可见 [THIRD-PARTY.md](THIRD-PARTY.md)。
