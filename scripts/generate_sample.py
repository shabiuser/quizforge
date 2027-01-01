"""Generate a synthetic OLE2 fake .doc question bank (Computer Organization sample).

Pure Python minimal OLE2/CDFV2 writer — no external tools or personal data required.
"""

from __future__ import annotations

import math
import struct
from pathlib import Path

SAMPLE_HTML = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <title>计算机组成原理精选练习题库（合成示例）</title>
  <style>
    body { font-family: SimSun, serif; }
    .messy-banner { color: gray; font-size: 12px; }
  </style>
</head>
<body>
  <h1>计算机组成原理精选练习题库（合成示例）</h1>

  <p>一、单项选择题（每题2分，共4题）</p>
  <div class="question">
    <p>1. 在冯·诺依曼体系结构计算机中，指令和数据在存储器中是以什么形式存放的？</p>
    <p>A. 分别存放在两个完全独立的物理存储器中</p>
    <p>B. 都以二进制代码形式存放在同一主存储器中</p>
    <p>C. 指令以十六进制存放，数据以十进制存放</p>
    <p>D. 仅由硬件电路硬连线表示，不进入主存</p>
    <p>答案：B</p>
    <p>解析：冯·诺依曼结构的核心思想之一是“存储程序”，指令和数据按二进制形式同等存放在主存储器中，由控制器按执行阶段区分。</p>
  </div>

  <div class="question">
    <p>2. 某 8 位机器数采用补码表示，其所能表示的带符号整数范围是？</p>
    <p>A. -127 ~ +127</p>
    <p>B. -128 ~ +127</p>
    <p>C. -128 ~ +128</p>
    <p>D. 0 ~ 255</p>
    <p>答案：B</p>
    <p>解析：n 位补码表示范围为 -2^(n-1) 到 2^(n-1)-1，因此 8 位补码范围为 -128 到 +127。</p>
  </div>

  <div class="question">
    <p>3. 下列关于 Cache 映射方式的描述中，冲突概率最低、硬件实现最复杂的是？</p>
    <p>A. 直接映射</p>
    <p>B. 2 路组相联映射</p>
    <p>C. 全相联映射</p>
    <p>D. 顺序映射</p>
    <p>答案：C</p>
    <p>解析：全相联映射允许主存任意块装入 Cache 任意行，冲突率最低，但检索时需要并行比较所有标签，硬件开销最大。</p>
  </div>

  <div class="question">
    <p>4. 在五段经典 RISC 流水线（IF、ID、EX、MEM、WB）中，通过“旁路/转发（Forwarding）”技术主要解决哪类冒险？</p>
    <p>A. 结构冒险（Structural Hazard）</p>
    <p>B. 数据冒险（Data Hazard）</p>
    <p>C. 控制冒险（Control Hazard）</p>
    <p>D. 中断冒险（Interrupt Hazard）</p>
    <p>答案：B</p>
    <p>解析：转发将 ALU 或访存阶段产生的结果直接送回后续指令的输入端，从而消除大部分写后读（RAW）数据冒险停顿。</p>
  </div>

  <p>二、判断题（每题2分，共2题）</p>
  <p>5. 采用补码进行加减运算时，符号位可以和数值位一起参加运算。</p>
  <p>答案：正确</p>
  <p>解析：补码运算将减法转化为加法，且符号位与数值位统一按模 2^n 运算，简化了 ALU 设计。</p>

  <p>6. 虚拟存储器的最大容量只受限于物理内存（DRAM）的实际大小。</p>
  <p>答案：错误</p>
  <p>解析：虚拟存储器容量受 CPU 虚地址位数和外存（磁盘/SSD）可用空间限制，而不是仅受物理内存容量限制。</p>

  <p>三、简答题（每题10分，共1题）</p>
  <p>7. 简述中断 I/O 方式与 DMA 方式在 CPU 介入程度和适用场景上的主要区别。</p>
  <p>答案：中断方式每传输一个字/字节需由 CPU 执行中断服务程序介入；DMA 方式由 DMA 控制器接管总线直接完成成块数据在主存与外设间传输，CPU 仅在传输开始和结束时介入。</p>
  <p>解析：中断适合低速、随机、小数据量设备（如键盘）；DMA 适合高速、连续、大块数据传输（如磁盘、网卡）。</p>
</body>
</html>
"""

FREESECT = 0xFFFFFFFF
ENDOFCHAIN = 0xFFFFFFFE
FATSECT = 0xFFFFFFFD
NOSTREAM = 0xFFFFFFFF
SECTOR_SIZE = 512


def _dir_entry(
    name: str,
    entry_type: int,
    color: int = 1,
    left_id: int = NOSTREAM,
    right_id: int = NOSTREAM,
    child_id: int = NOSTREAM,
    start_sector: int = ENDOFCHAIN,
    stream_size: int = 0,
) -> bytes:
    """Build a 128-byte OLE2 directory entry."""
    if name:
        encoded = (name + "\x00").encode("utf-16-le")
        name_len = len(encoded)
        name_buf = encoded.ljust(64, b"\x00")
    else:
        name_buf = b"\x00" * 64
        name_len = 0
    return struct.pack(
        "<64sHBBIII16sIQQIQ",
        name_buf,
        name_len,
        entry_type,  # 5=root, 2=stream, 0=empty
        color,       # 0=red, 1=black
        left_id,
        right_id,
        child_id,
        b"\x00" * 16,  # CLSID
        0,             # state bits
        0,             # creation time
        0,             # modified time
        start_sector,
        stream_size,
    )


def build_fake_ole2_doc(payload: bytes, stream_name: str = "WordDocument") -> bytes:
    """Wrap arbitrary payload bytes inside a minimal valid OLE2/CDFV2 file.

    Always pads stream size >= 4096 bytes so it stays in the regular FAT
    (avoiding mini-FAT complexity) and is cleanly readable by olefile / Word.
    """
    min_stream_size = 4096
    padded_payload = payload.ljust(min_stream_size, b" ")
    num_data_sectors = math.ceil(len(padded_payload) / SECTOR_SIZE)
    data_bytes = padded_payload.ljust(num_data_sectors * SECTOR_SIZE, b"\x00")

    # Sector layout:
    # 0: FAT sector
    # 1: Directory sector (4 entries * 128 = 512 bytes)
    # 2 .. 2+num_data_sectors-1: stream data sectors
    fat_sector_idx = 0
    dir_sector_idx = 1
    data_start_idx = 2

    fat_entries = [FREESECT] * (SECTOR_SIZE // 4)
    fat_entries[fat_sector_idx] = FATSECT
    fat_entries[dir_sector_idx] = ENDOFCHAIN
    for i in range(num_data_sectors):
        sec = data_start_idx + i
        fat_entries[sec] = (sec + 1) if i < num_data_sectors - 1 else ENDOFCHAIN
    fat_sector = struct.pack("<128I", *fat_entries)

    dir_sector = (
        _dir_entry("Root Entry", entry_type=5, color=1, child_id=1, start_sector=ENDOFCHAIN, stream_size=0)
        + _dir_entry(
            stream_name,
            entry_type=2,
            color=1,
            start_sector=data_start_idx,
            stream_size=len(padded_payload),
        )
        + _dir_entry("", entry_type=0)
        + _dir_entry("", entry_type=0)
    )

    difat = [fat_sector_idx] + [FREESECT] * 108
    header = struct.pack(
        "<8s16sHHHHH6sIIIIIIIII",
        b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1",  # Magic signature
        b"\x00" * 16,                         # CLSID
        0x003E,                               # Minor version
        0x0003,                               # Major version (v3, 512-byte sectors)
        0xFFFE,                               # Byte order (little-endian)
        9,                                    # Sector shift (2^9 = 512)
        6,                                    # Mini sector shift (2^6 = 64)
        b"\x00" * 6,                          # Reserved (6 bytes)
        0,                                    # Num dir sectors (0 for v3)
        1,                                    # Num FAT sectors
        dir_sector_idx,                       # First directory sector location
        0,                                    # Transaction signature
        0x00001000,                           # Mini stream cutoff size (4096)
        ENDOFCHAIN,                           # First mini FAT sector
        0,                                    # Num mini FAT sectors
        ENDOFCHAIN,                           # First DIFAT sector
        0,                                    # Num DIFAT sectors
    ) + struct.pack("<109I", *difat)

    # Header struct above is 8+16+12+32 = 68 bytes? Let's verify exact size = 512 bytes!
    assert len(header) == 512, f"Expected 512-byte OLE2 header, got {len(header)}"
    return header + fat_sector + dir_sector + data_bytes


def main() -> None:
    repo_root = Path(__file__).resolve().parent.parent
    examples_dir = repo_root / "examples"
    examples_dir.mkdir(parents=True, exist_ok=True)
    out_path = examples_dir / "sample_computer_org.doc"
    out_path.write_bytes(build_fake_ole2_doc(SAMPLE_HTML.encode("utf-8")))
    print(f"Generated synthetic OLE2 fake .doc sample: {out_path} ({out_path.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
