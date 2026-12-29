"""
道路坑洼检测 - 模型训练脚本（改进版）

相比原始版本的主要改动：
1. 默认使用合并后的大数据集 dataset_merged.yaml（多来源、去重、重新划分）
2. 支持 GPU 自动选择（torch.cuda.is_available()），CPU 时自动回退
3. 换用更强的骨干 yolov8s（可命令行切回 yolov8n）
4. 增加训练轮次到 100，并启用 cos_lr + 早停 patience=30
5. 针对道路病害场景加强数据增强（缩放/旋转/平移/HSV/mosaic/mixup）
6. 训练结束在验证集上评估并打印 mAP50 / mAP50-95

用法：
    python train.py                          # 默认：merged 数据集 + yolov8s + GPU
    python train.py --model yolov8n.pt --epochs 60 --imgsz 640 --batch 16
"""
import argparse
import json
import os
import time
from pathlib import Path

# conda 环境 + pip 版 torch 常出现 OpenMP 运行库重复加载，这里允许重复以免训练中断
os.environ.setdefault("KMP_DUPLICATE_LIB_OK", "TRUE")

import torch
from ultralytics import YOLO

PROJECT_ROOT = Path(__file__).parent
# 优先使用 4 类数据集；没有则回退到单类合并数据集
MULTI_YAML = PROJECT_ROOT / "dataset_multiclass.yaml"
MERGED_YAML = PROJECT_ROOT / "dataset_merged.yaml"
RAW_YAML = PROJECT_ROOT / "dataset" / "pothole.yaml"
# runs 输出目录放在项目上级（路径不含中文，避免 torch.save 失败）
RUNS_DIR = PROJECT_ROOT.parent / "road_runs"


def parse_args():
    p = argparse.ArgumentParser(description="道路坑洼检测 - 训练")
    p.add_argument("--data", type=str, default=None,
                   help="数据集配置 (默认优先 dataset_merged.yaml)")
    p.add_argument("--model", type=str, default="yolov8s.pt",
                   help="预训练模型 (默认 yolov8s.pt，可用 yolov8n.pt 提速)")
    p.add_argument("--warm-start", type=str, default=None,
                   help="从已有 .pt 迁移权重（架构不一致的层自动跳过，用于换 P2 头续训）")
    p.add_argument("--epochs", type=int, default=40)
    p.add_argument("--imgsz", type=int, default=896)
    p.add_argument("--batch", type=int, default=8)
    p.add_argument("--device", type=str, default=None,
                   help="设备: '0' 使用 GPU，'cpu' 使用 CPU（默认自动选择）")
    p.add_argument("--name", type=str, default="multiclass_yolov8s_896",
                   help="训练结果目录名（目录已存在时自动追加时间戳，不会覆盖旧结果）")
    p.add_argument("--workers", type=int, default=4,
                   help="数据加载进程数（0 最稳但最慢，Windows 建议 4）")
    p.add_argument("--cache", type=str, default="false",
                   help="数据集缓存: false / ram / disk（ram 提速明显，需约 1.2GB 内存）")
    p.add_argument("--seed", type=int, default=42, help="随机种子，保证结果可复现")
    p.add_argument("--resume", action="store_true",
                   help="从上次中断处续训（自动定位 last.pt）")
    return p.parse_args()


def main():
    args = parse_args()

    if args.data:
        data_yaml = Path(args.data)
    elif MULTI_YAML.exists():
        data_yaml = MULTI_YAML
    else:
        data_yaml = MERGED_YAML if MERGED_YAML.exists() else RAW_YAML
    if not data_yaml.exists():
        raise SystemExit(f"[错误] 数据集配置不存在: {data_yaml}")

    device = args.device or ("0" if torch.cuda.is_available() else "cpu")
    cache = False if str(args.cache).lower() in ("false", "0", "none") else args.cache

    # 结果目录已存在且不是续训时，追加时间戳，避免覆盖历史 results.csv 和曲线图
    run_name = args.name
    run_dir = RUNS_DIR / "detect" / run_name
    if run_dir.exists() and not args.resume:
        run_name = f"{args.name}_{time.strftime('%Y%m%d_%H%M%S')}"
        run_dir = RUNS_DIR / "detect" / run_name
        print(f"[提示] 同名结果目录已存在，本次输出到: {run_name}")

    print("=" * 60)
    print("道路坑洼检测 - YOLOv8 训练（改进版）")
    print("=" * 60)
    print(f"数据集配置: {data_yaml}")
    print(f"预训练模型: {args.model}")
    print(f"训练轮数:   {args.epochs}")
    print(f"图像尺寸:   {args.imgsz}")
    print(f"批次大小:   {args.batch}")
    print(f"设备:       {device}" + ("" if device == "cpu" else " (GPU)"))
    print(f"缓存:       {cache}")
    print(f"结果目录:   {run_dir}")
    print("=" * 60)

    # 续训：直接加载上次的 last.pt，行为最可靠
    last_pt = RUNS_DIR / "detect" / args.name / "weights" / "last.pt"
    if args.resume:
        if not last_pt.exists():
            raise SystemExit(f"[错误] 找不到可续训的权重: {last_pt}")
        weights = str(last_pt)
        print(f"续训权重:   {weights}")
    else:
        # 本地权重优先（GitHub 权重下载可能不可达时避免联网失败）
        weights = args.model
        if not Path(weights).exists():
            for cand in (PROJECT_ROOT / weights, PROJECT_ROOT.parent / "_dl" / weights):
                if cand.exists():
                    weights = str(cand)
                    break
        print(f"权重文件:   {weights}")

    model = YOLO(weights)
    if args.warm_start:
        print(f"迁移权重:   {args.warm_start}")
        model.load(args.warm_start)

    model.train(
        data=str(data_yaml),
        epochs=args.epochs,
        imgsz=args.imgsz,
        batch=args.batch,
        device=device,
        workers=args.workers,
        cache=cache,
        seed=args.seed,
        project=str(RUNS_DIR / "detect"),
        name=run_name,
        exist_ok=True,
        resume=args.resume,
        # 优化器与学习率
        optimizer="AdamW",
        lr0=0.001,
        lrf=0.01,
        momentum=0.937,
        weight_decay=0.0005,
        warmup_epochs=5.0,
        cos_lr=True,
        # 4 类分类损失权重：0.3 会让裂缝/网裂互相混淆，提高到 0.6
        cls=0.6,
        # 数据增强（道路病害：尺度差异大、视角低、光照变化明显）
        hsv_h=0.015,
        hsv_s=0.7,
        hsv_v=0.4,
        degrees=8.0,
        translate=0.15,
        # 高空俯拍目标更小：扩大尺度扰动范围，让模型见过更小的病害
        scale=0.7,
        shear=2.0,
        perspective=0.0005,
        flipud=0.0,
        fliplr=0.5,
        # mosaic 制造尺度/背景多样性，对俯拍泛化有帮助；mixup 会让裂缝边界变糊，关闭
        mosaic=0.8,
        mixup=0.0,
        close_mosaic=10,
        # 训练控制
        patience=30,
        save=True,
        save_period=1,
        plots=True,
        val=True,
        verbose=True,
    )

    print("\n[验证] 在验证集上评估最佳模型 ...")
    metrics = model.val(data=str(data_yaml), split="val")
    result = {
        "mAP50": round(float(metrics.box.map50), 4),
        "mAP50-95": round(float(metrics.box.map), 4),
        "precision": round(float(metrics.box.mp), 4),
        "recall": round(float(metrics.box.mr), 4),
    }
    print(f"mAP50:     {result['mAP50']:.4f}")
    print(f"mAP50-95:  {result['mAP50-95']:.4f}")
    print(f"Precision: {result['precision']:.4f}")
    print(f"Recall:    {result['recall']:.4f}")

    best = run_dir / "weights" / "best.pt"
    # 指标落盘，方便多次训练后横向对比
    (run_dir / "metrics.json").write_text(
        json.dumps({"run": run_name, "imgsz": args.imgsz, "epochs": args.epochs,
                    "model": args.model, **result}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"\n最佳模型: {best}")
    print(f"指标已保存: {run_dir / 'metrics.json'}")
    print("推理命令: python detect.py --source <图片或视频路径>")


if __name__ == "__main__":
    main()
