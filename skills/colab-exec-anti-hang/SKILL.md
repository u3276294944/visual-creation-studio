---
name: colab-exec-anti-hang
description: Colab 远端命令防卡死：在通过 `colab exec` 执行 Google Colab 远端命令时防止握手超时与进程卡死。适用于调用 `google-colab-cli` 或 `jupyter_kernel_client` 运行远端命令时出现 10 秒握手超时、WebSocket 阻塞或进程无响应的场景。
---

# Colab 远端命令防卡死

## 操作步骤

1. **单次或脚本调用：放宽握手超时**
   - 执行 `colab exec` 时显式传入环境变量 `REQUEST_TIMEOUT=60`，将默认的 10 秒握手上限放宽至 60 秒。
   - 规则：不要直接裸跑无超时设置的 `colab exec`，因为远端实例高负载或冷启动时 10 秒握手极易超时断连。

2. **治本方案：为本机客户端打补丁**
   - 定位本机安装的 `google-colab-cli` 与 `jupyter_kernel_client` 源码，应用以下三项修改：
     1. 调高默认的 `REQUEST_TIMEOUT`（如设为 `60`）。
     2. 将 WebSocket 线程设为 `daemon=True`。
     3. 补齐 `finally: runtime.stop()` 清理逻辑。
   - 规则：不要遗漏 `daemon=True` 或 `finally: runtime.stop()`，否则主进程在异常或结束时会被非守护线程阻塞而卡死。

3. **长耗时任务：远端后台化与本机守护**
   - 对于依赖安装、模型训练等长耗时操作，使用 `colab exec` 在远端以后台进程启动（记录 PID 与日志路径）并立即返回，由本机守护脚本轮询日志与状态。
   - 规则：不要用单次同步 `colab exec` 死等长任务完成，因为长连接中断会导致进程挂起且丢失后续输出。

## 结果要求与验收方式

- **结果要求**：向用户说明已采用的防卡死方式（`REQUEST_TIMEOUT=60` 或本机补丁的三项改动）；若同时启动了远端后台任务，需一并给出远端 PID、日志路径及后续核验方式。
- **验收方式**：运行一次 `REQUEST_TIMEOUT=60 colab exec ...` 轻量命令（如状态检查或 `echo ok`），确认能够正常返回输出且本地进程干净退出、无残留挂起。
