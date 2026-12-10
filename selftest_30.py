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


def main():
    check("版本号 = 3.1", sa.APP_VER == "3.1", sa.APP_VER)
    check("标题不含 OTA", "OTA" not in sa.APP_TITLE, sa.APP_TITLE)

    tags = [r["tag"] for r in sa.DEFAULT_LOG_RULES]
    check("默认规则 9 条", len(tags) == 9, str(tags))
    check("tag 不重复", len(set(tags)) == len(tags), str(tags))
    check("sys tag 仍在（代码硬引用）", "sys" in tags, str(tags))
    check("出错规则排第一", sa.DEFAULT_LOG_RULES[0]["tag"] == "bad")
    check("ZET6 关键字齐全",
          {"[APP]", "[RFID]", "[FP]", "[UART]", "[STAT]"} <=
          {r["pattern"] for r in sa.DEFAULT_LOG_RULES})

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

    # 命令台显隐开关（界面显示开关移进设置窗口后新增）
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
    check("改命令表后按钮重建", after == 2 and before != after,
          "before={} after={}".format(before, after))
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
        ("[FP] saved id=2", "fp"),
        ("[FP] loaded id=2", "fp"),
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

    root.destroy()
    print("-" * 40)
    print("ALL PASS" if not FAILS else "FAILED: {}".format(", ".join(FAILS)))
    return 0 if not FAILS else 1


if __name__ == "__main__":
    sys.exit(main())
