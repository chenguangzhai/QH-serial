# -*- coding: utf-8 -*-
"""3.0 改造自检：不连板子也能验证"OTA 面板折叠"和"规则表换卡"是否生效。

用法：python selftest_30.py
退出码 0 = 全过；1 = 有断言失败（会打印哪一条）。
窗口全程 withdraw()，不会闪出来打扰人。
"""
import sys
import tkinter as tk

import serial_assist as sa

FAILS = []


def check(name, ok, extra=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + extra))
    if not ok:
        FAILS.append(name)


def _raises(fn):
    try:
        fn()
        return False
    except Exception:
        return True


def main():
    check("版本号 = 4.3", sa.APP_VER == "4.3", sa.APP_VER)
    check("标题不含 OTA", "OTA" not in sa.APP_TITLE, sa.APP_TITLE)

    tags = [r["tag"] for r in sa.DEFAULT_LOG_RULES]
    check("默认规则条数", len(tags) == 29, str(len(tags)))
    check("tag 不重复", len(set(tags)) == len(tags), str(tags))
    check("sys tag 仍在（代码硬引用）", "sys" in tags, str(tags))
    check("出错规则排第一", sa.DEFAULT_LOG_RULES[0]["tag"] == "bad")
    check("当前固件关键字齐全",
          {"[CLI]", "[LINK]", "[TX]", "[ROLE]", "[APP]"} <=
          {r["pattern"] for r in sa.DEFAULT_LOG_RULES})

    # ---- Modbus RTU 协议层（4.0）：不接板子也能验帧 ----
    # 已知测试向量：01 03 00 00 00 02 的 CRC = 0x0BC4，帧里低字节在前 = C4 0B
    known = bytes.fromhex("01 03 00 00 00 02")
    crc = sa.crc16_modbus(known)
    check("CRC16 标准向量", (crc & 0xFF, crc >> 8) == (0xC4, 0x0B),
          "{:04X}".format(crc))

    # 5 种功能码组帧：长度与关键字节都对得上
    frames = {
        1: sa.mb_build_request(1, 1, 0, 8),
        5: sa.mb_build_request(5, 1, 0, 1, [1]),
        3: sa.mb_build_request(3, 1, 0, 2),
        6: sa.mb_build_request(6, 1, 0, 1, [100]),
        16: sa.mb_build_request(16, 1, 0, 2, [100, 200]),
    }
    check("03 帧 = 8 字节", len(frames[3]) == 8)
    check("03 帧内容", frames[3].hex() == "010300000002c40b",
          frames[3].hex())
    check("05 线圈开除值 0xFF00", frames[5][4:6] == b"\xff\x00",
          frames[5].hex())
    check("06 写值 100", frames[6][4:6] == b"\x00\x64", frames[6].hex())
    check("16 帧字节数 = 4", frames[16][6] == 4, frames[16].hex())
    for fc, fr in frames.items():
        crc = sa.crc16_modbus(fr[:-2])
        check("功能码 {} 帧 CRC 自洽".format(fc),
              fr[-2] == (crc & 0xFF) and fr[-1] == (crc >> 8))
    check("从站地址越界被拒",
          _raises(lambda: sa.mb_build_request(3, 300, 0, 1)))
    check("16 数值个数不符被拒",
          _raises(lambda: sa.mb_build_request(16, 1, 0, 2, [1])))

    # 拆响应：03 读两个寄存器 10 / 20
    body = bytes.fromhex("01 03 04 00 0A 00 14")
    crc = sa.crc16_modbus(body)
    ok, txt, vals = sa.mb_parse_response(body + bytes((crc & 0xFF, crc >> 8)), 3, 2)
    check("03 响应解析", ok and vals == [10, 20], "{} {}".format(txt, vals))
    bad = bytearray(body + bytes((crc & 0xFF, crc >> 8)))
    bad[-1] ^= 0xFF
    ok, txt, _ = sa.mb_parse_response(bad, 3, 2)
    check("CRC 错误被挡住", not ok and "CRC" in txt, txt)
    exc = bytes.fromhex("01 83 02")
    crc = sa.crc16_modbus(exc)
    ok, txt, _ = sa.mb_parse_response(exc + bytes((crc & 0xFF, crc >> 8)), 3, 2)
    check("异常帧翻成中文", not ok and "非法数据地址" in txt, txt)
    check("期望响应长度 03×2 = 9", sa.mb_expected_len(3, 2) == 9)
    check("期望响应长度 01×9 = 7", sa.mb_expected_len(1, 9) == 7)

    # ---- 帧测试辅助（4.1）----
    check("HEX 空格分隔", sa.ft_parse_hex("01 03 00 00") == bytes.fromhex("01030000"))
    check("HEX 逗号分隔", sa.ft_parse_hex("01,03,00,00") == bytes.fromhex("01030000"))
    check("HEX 中文逗号", sa.ft_parse_hex("01，03，00，00") == bytes.fromhex("01030000"))
    check("HEX 连续串", sa.ft_parse_hex("01030000") == bytes.fromhex("01030000"))
    check("HEX 空报文", sa.ft_parse_hex("  ") == b"")
    check("HEX 奇数长度被拒", _raises(lambda: sa.ft_parse_hex("0103 0")))
    check("HEX 非法字符被拒", _raises(lambda: sa.ft_parse_hex("ZZ 03")))
    fr = bytes.fromhex("01 03 00 00 00 02 c4 0b")
    a, b = sa.ft_split_frame(fr, 3)
    check("拆帧前半", a == fr[:3], a.hex())
    check("拆帧后半", b == fr[3:], b.hex())
    check("拆帧位置 0 被拒", _raises(lambda: sa.ft_split_frame(fr, 0)))
    check("拆帧位置越界被拒", _raises(lambda: sa.ft_split_frame(fr, len(fr))))
    check("HEX 显示格式", sa.ft_hex(fr) == "01 03 00 00 00 02 C4 0B", sa.ft_hex(fr))
    check("快速生成读帧=03帧",
          sa.mb_build_request(3, 1, 0, 2) == fr)

    # 发送回显：文字优先，二进制才退回十六进制
    prev = [
        (b"help\r\n", "help\\r\\n"),
        ("参数 7\r\n".encode("utf-8"), "参数 7\\r\\n"),
        (b"\x01\xa0\xff", "01 A0 FF"),
        (b"x" * 80, "x" * 64 + " ..."),
    ]
    for payload, want in prev:
        got = sa.format_tx_preview(payload)
        check("发送回显 " + repr(payload)[:18], got == want, "want={!r} got={!r}".format(want, got))

    root = tk.Tk()
    root.withdraw()
    app = sa.OtaSerialApp(root)
    root.update_idletasks()

    # 注意：窗口是 withdraw 的，winfo_ismapped() 恒为 False，不能用来判显隐。
    # grid_remove 会把控件的「几何管理器」清空，grid() 后恢复成 "grid"，
    # 所以看 winfo_manager() 才是真实状态。
    def managed(w):
        return w.winfo_manager() != ""

    check("默认折叠（show_ota=False）",
          app.ota_var.get() is False and not managed(app.fw_col))
    app.ota_var.set(True)
    app._apply_ota_visible(persist=False)
    root.update_idletasks()
    check("勾上后展开", managed(app.fw_col), app.fw_col.winfo_manager())
    app.ota_var.set(False)
    app._apply_ota_visible(persist=False)
    root.update_idletasks()
    check("取消后折叠", not managed(app.fw_col), app.fw_col.winfo_manager())

    # Modbus 面板显隐（4.0）
    check("Modbus 面板默认折叠",
          app.mb_var.get() is False and not managed(app.mb_col),
          app.mb_col.winfo_manager())
    app.mb_var.set(True)
    app._apply_modbus_visible(persist=False)
    root.update_idletasks()
    check("勾上后 Modbus 面板展开", managed(app.mb_col),
          app.mb_col.winfo_manager())
    app.mb_var.set(False)
    app._apply_modbus_visible(persist=False)
    root.update_idletasks()

    # 命令台显隐开关（界面显示开关移进设置窗口后新增）
    # 4.1：双标签页
    check("双标签页已建立", len(app.tabs.tabs()) == 2, str(app.tabs.tabs()))
    check("串口页有接收区", hasattr(app, "ch_a") and hasattr(app, "ch_b"))
    check("帧测试页控件齐全",
          all(hasattr(app, x) for x in ("ft_msg", "ft_rx", "ft_target",
                                        "ft_split", "ft_cut", "ft_mode")))
    # 2026-12-17：帧测试页默认隐藏，设置里勾选后才显示；切换时不能卡在被隐藏的页
    orig_ft_tab = app.ft_tab_var.get()
    app.tabs.select(app.page_frame)
    app.ft_tab_var.set(False)
    app._apply_ft_visible(persist=False)
    root.update_idletasks()
    check("取消勾选后帧测试页隐藏",
          str(app.tabs.tab(app.page_frame, "state")) == "hidden",
          str(app.tabs.tab(app.page_frame, "state")))
    check("隐藏当前帧测试页后回到串口页", app.tabs.index("current") == 0,
          str(app.tabs.index("current")))
    app.ft_tab_var.set(True)
    app._apply_ft_visible(persist=False)
    root.update_idletasks()
    check("勾选后帧测试页显示",
          str(app.tabs.tab(app.page_frame, "state")) == "normal",
          str(app.tabs.tab(app.page_frame, "state")))
    app.ft_tab_var.set(orig_ft_tab)
    app._apply_ft_visible(persist=False)
    root.update_idletasks()

    check("命令台默认显示", app.cmd_var.get() is True and managed(app.cmd_bar),
          app.cmd_bar.winfo_manager())
    app.cmd_var.set(False)
    app._apply_cmd_visible(persist=False)
    root.update_idletasks()
    check("关命令台后隐藏", not managed(app.cmd_bar), app.cmd_bar.winfo_manager())
    app.cmd_var.set(True)
    app._apply_cmd_visible(persist=False)
    root.update_idletasks()
    check("再开命令台后显示", managed(app.cmd_bar), app.cmd_bar.winfo_manager())

    # 命令台按钮
    check("按钮表已加载", len(app.cmd_buttons) > 0, str(app.cmd_buttons))
    check("按钮表条数 = 配置条数",
          len(app.cmd_buttons) == len(sa.load_cmd_buttons(app.cfg)),
          "{} vs {}".format(len(app.cmd_buttons),
                            len(sa.load_cmd_buttons(app.cfg))))
    check("按钮 text 不为空",
          all(b["text"].strip() for b in app.cmd_buttons))
    bad_cfg = {"cmd_buttons": ["oops", {"label": "", "text": "x"},
                               {"label": "ok", "text": ""}, None]}
    check("坏配置回退默认表",
          len(sa.load_cmd_buttons(bad_cfg)) == len(sa.DEFAULT_CMD_BUTTONS))
    check("部分坏项只留好的",
          [b["label"] for b in sa.load_cmd_buttons(
              {"cmd_buttons": [{"label": "A", "text": "a"}, "junk"]})] == ["A"])

    # 命令台可改：命令表是 pending 深拷贝源，按钮按 label 显示、按 text 发送
    check("命令按钮有 label 和 text 两字段",
          all("label" in b and "text" in b for b in app.cmd_buttons))
    check("按钮容器已建立", hasattr(app, "cmd_btns_frame"))
    before = len(app.cmd_btns_frame.winfo_children())
    app.cmd_buttons = [{"label": "风扇50%", "text": "fan 50"},
                       {"label": "测试", "text": "hello"}]
    app._fill_cmd_buttons()
    root.update_idletasks()
    after = len(app.cmd_btns_frame.winfo_children())
    # 2026-12-14：命令表后面固定追加一个「全部命令」入口，所以是 2+1=3
    check("改命令表后按钮重建", after == 3 and before != after,
          "before={} after={}".format(before, after))

    # 命令面板（2026-12-14）：分组非空、每条字段齐全、覆盖关键命令
    check("命令面板已加载", len(app.cmd_palette) >= 1, str(len(app.cmd_palette)))
    check("命令面板每组非空", all(g["items"] for g in app.cmd_palette))
    check("命令面板条目字段齐全",
          all(it.get("label") and it.get("text") and "help" in it
              for g in app.cmd_palette for it in g["items"]))
    check("命令面板覆盖关键命令",
          {"link", "sensor", "relay 0 1", "touch"} <=
          {it["text"] for g in app.cmd_palette for it in g["items"]})
    # 输出到哪个串口跟随底部发送框的「发送到」下拉
    check("命令台跟随发送框选口",
          app.txt_target.current() in (0, 1) and len(app.channels) == 2)

    # 字号规则表已挂到接收区（少一条都会让对应日志没颜色）
    for r in app.log_rules:
        try:
            app.ch_a.rx.tag_cget(r["tag"], "foreground")
        except tk.TclError as e:
            check("接收区 tag " + r["tag"], False, str(e))

    # 拿本工程真实日志样例过一遍分类器，确认颜色分配对得上
    samples = [
        ("[APP] buzzer(PB9) + fan(PC6/TIM8) ready", "app"),
        ("[UART] debug(USART2)=115200 lora(USART1)=9600", "uart"),
        ("[RFID] rc522 ready, version=0x18", "rfid"),
        ("[RFID] UID=90 91 5C 25 type=0400", "rfid"),
        ("[LINK] effective: usart2=none usart3=zigbee uart4=4g", "link"),
        ("[TX] lora \"{\"Temp\":\"25.2\"}\"", "tx"),
        ("[STAT] heap=... rx=12", "stat"),
        ("$D,1,7,42,26.83,45.12,176209,1606,3", "frame"),
        ("$P,43", "frame"),
        ("[RFID] read timeout", "bad"),          # 同一条里两个关键字 → 红的优先
        ("OTA verify FAIL", "bad"),
        ("plain text", None),
    ]
    for line, want in samples:
        got = app.classify(line)
        check("着色调度 " + line[:22], got == want, "want={} got={}".format(want, got))

    # 2026-12-17：一行分多块到达时，旧 role tag 不能让前半行保持橙色。
    # 第一块还没有 "SMOKE"（含 OK），命中 role；第二块含 SMOKE 后整行应改为 good。
    app.ch_a.timestamp.set(False)
    app.ch_a.clear_rx()
    app.ch_a._render(b'[ROLE] GATEWAY tx [{"id":"Temp","value":"17.3"},{"id":"Hum"')
    root.update_idletasks()
    first_tags = app.ch_a.rx.tag_names("1.0")
    check("分块首包命中 role", "role" in first_tags, str(first_tags))
    app.ch_a._render(b'":"56.7"},{"id":"SMOKE","value":"10000"}]\r\n')
    root.update_idletasks()
    first_tags = app.ch_a.rx.tag_names("1.0")
    smoke_pos = app.ch_a.rx.search("SMOKE", "1.0", "2.0")
    smoke_tags = app.ch_a.rx.tag_names(smoke_pos) if smoke_pos else ()
    check("续包后整行只保留 good",
          "good" in first_tags and "role" not in first_tags and
          "good" in smoke_tags and "role" not in smoke_tags,
          "start={} smoke={}".format(first_tags, smoke_tags))
    names = list(app.ch_a.rx.tag_names())
    check("good 的 Tk 优先级高于 role",
          names.index("good") > names.index("role"), str(names))

    root.destroy()
    print("-" * 40)
    print("ALL PASS" if not FAILS else "FAILED: {}".format(", ".join(FAILS)))
    return 0 if not FAILS else 1


if __name__ == "__main__":
    sys.exit(main())
