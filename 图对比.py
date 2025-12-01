# -*- coding: utf-8 -*-
"""
仅绘制：原始信号（时域）与 去直流+5σ截断+带通（时域） 两张图
支持单文件或批量目录（所有 .mat）
输出：每个 .mat 生成一个 PNG： <原文件名>_raw_vs_bp.png

依赖：numpy, scipy, matplotlib, scipy.io, pandas (可选)
在 Anaconda 下运行或 Jupyter 中执行均可
"""

import os
import glob
import numpy as np
import matplotlib.pyplot as plt
from scipy.io import loadmat
from scipy.signal import butter, filtfilt
import warnings
warnings.filterwarnings("ignore")

# ========== 配置 ==========
# 单文件模式：将 mat_path 设为文件路径；批量模式：mat_path = None 并设置 target_dir
mat_path = None
target_dir = r"D:\题目\E题\数据集\数据集\目标域数据集"  # 若使用单文件，请设 mat_path 并把 target_dir 留空或忽略
output_dir = os.path.join(target_dir, "preproc_time_plots")
os.makedirs(output_dir, exist_ok=True)

assumed_fs = 32000        # 若 .mat 内无采样率信息，可把它设为真实值（通常目标域为 32000）
lowcut = 500              # 带通低频 (Hz)
highcut = 5000            # 带通高频 (Hz)
butter_order = 4
clip_sigma = 5.0          # 5σ 截断
max_plot_points = 8192    # 绘图时最多显示点数（避免太长）
# ==========================

def find_signal_in_mat(d):
    keys = [k for k in d.keys() if not k.startswith("__")]
    # 优先寻找常见通道名
    preferred = ['DE','FE','BA','drive','fan','base']
    for p in preferred:
        for k in keys:
            if p.upper() in k.upper():
                arr = np.array(d[k]).squeeze()
                if arr.ndim == 1 and arr.size > 100:
                    return arr.astype(float), k
    # 回退：第一个一维长数组
    for k in keys:
        arr = np.array(d[k]).squeeze()
        if arr.ndim == 1 and arr.size > 100:
            return arr.astype(float), k
    return None, None

def try_detect_fs(d):
    keys = [k for k in d.keys() if not k.startswith("__")]
    for k in keys:
        if any(x in k.upper() for x in ['FS','SAMPL','SRATE','SAMPLE']):
            try:
                v = np.array(d[k]).squeeze()
                val = float(np.ravel(v)[0])
                if val > 100:  # 排除 RPM 等
                    return int(round(val))
            except:
                pass
    # 没检测到返回 None
    return None

def dc_clip_and_bandpass(sig, fs, low=500, high=5000, order=4, clip_sigma=5.0):
    """
    去直流 -> 5σ截断 -> Butterworth 带通 (零相位 filtfilt)
    """
    x = sig - np.mean(sig)
    s = np.std(x)
    if s > 0:
        thr = clip_sigma * s
        x = np.clip(x, -thr, thr)
    nyq = fs / 2.0
    lown = max(1e-6, low/nyq)
    highn = min(0.9999, high/nyq)
    b, a = butter(order, [lown, highn], btype='band')
    x = filtfilt(b, a, x)
    return x

def process_mat_file(path, outdir):
    try:
        d = loadmat(path)
    except Exception as e:
        print(f"[跳过] 无法读取 {os.path.basename(path)}: {e}")
        return
    sig, key = find_signal_in_mat(d)
    if sig is None:
        print(f"[跳过] 未找到可用信号变量：{os.path.basename(path)}")
        return
    fs_detected = try_detect_fs(d)
    fs = fs_detected if fs_detected else assumed_fs

    # 生成处理后信号（若未检测到 fs，仍会用 assumed_fs）
    sig_raw = sig.astype(float)
    sig_bp = dc_clip_and_bandpass(sig_raw, fs, low=lowcut, high=highcut, order=butter_order, clip_sigma=clip_sigma)

    # 截取展示段，时间轴
    N = min(len(sig_raw), max_plot_points)
    t = np.arange(N) / float(fs)

    raw_seg = sig_raw[:N]
    bp_seg = sig_bp[:N]

    # 绘图（仅两子图）
    plt.rcParams['font.sans-serif'] = ['SimHei']  # 中文支持（失败时 matplotlib 自动回退）
    plt.rcParams['axes.unicode_minus'] = False
    fig, axes = plt.subplots(2,1, figsize=(12,6), sharex=True)
    fig.suptitle(f"{os.path.basename(path)}   变量: {key}   采样率检测: {fs_detected}", fontsize=11)

    axes[0].plot(t, raw_seg, linewidth=0.6)
    axes[0].set_ylabel("幅值")
    axes[0].set_title("原始信号（时域）")

    axes[1].plot(t, bp_seg, linewidth=0.6, color='tab:orange')
    axes[1].set_ylabel("幅值")
    axes[1].set_xlabel("时间 (s)")
    axes[1].set_title(f"去直流 + 5σ截断 + 带通 ({lowcut}-{highcut} Hz)")

    plt.tight_layout(rect=[0,0,1,0.95])
    outname = os.path.splitext(os.path.basename(path))[0] + "_raw_vs_bp.png"
    outpath = os.path.join(outdir, outname)
    fig.savefig(outpath, dpi=200)
    plt.close(fig)
    print("已保存：", outpath)

def main():
    files = []
    if mat_path and os.path.exists(mat_path):
        files = [mat_path]
    else:
        files = glob.glob(os.path.join(target_dir, "*.mat"))
    if not files:
        print("未找到待处理文件，请检查 mat_path 或 target_dir 设置。")
        return
    for f in files:
        process_mat_file(f, output_dir)
    print("全部处理完成，输出目录：", output_dir)

if __name__ == "__main__":
    main()
