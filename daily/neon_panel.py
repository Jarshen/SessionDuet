"""Local desktop controls for the Neon preset. Delivery runs in Antigravity."""
from contextlib import closing
import json
import os
from pathlib import Path
import subprocess
import time
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import neon

STATES = dict(queued="等待", sending="提交中", submitted="已提交", unknown="待核对", closed="已核对")


def clock(t):
    return time.strftime("%m-%d %H:%M:%S", time.localtime(t))


def startup():
    path = Path(os.environ["LOCALAPPDATA"]) / "Programs/antigravity/Antigravity.exe"
    subprocess.Popen([str(path)], cwd=path.parent,
                     env={k:v for k,v in os.environ.items() if not k.startswith("CODEX_")})


class Panel:
    def __init__(self, root, folder):
        self.root = root
        root.title("SessionDuet   /   Neon × Astra")
        root.geometry("930x630")
        root.minsize(760, 520)
        root.option_add("*Font", ("Microsoft YaHei UI", 10))
        box = ttk.Frame(root, padding=18)
        box.pack(fill="both", expand=True)
        bar = ttk.Frame(box)
        bar.pack(fill="x")
        ttk.Label(bar, text="Neon  ×  Astra", font=("Segoe UI", 17, "bold")).pack(side="left")
        self.status = ttk.Label(bar)
        self.status.pack(side="right")
        tools = ttk.Frame(box)
        tools.pack(fill="x", pady=10)
        self.folder = folder.resolve()
        self.directory = ttk.Label(tools, text=str(self.folder))
        self.directory.pack(side="left")
        for title, action in [("打开 Astra", self.astra), ("打开 Antigravity", startup),
                              ("选择项目", self.choose)]:
            ttk.Button(tools, text=title, command=self.guard(action)).pack(side="right", padx=3)
        self.options = {}
        self.boxes = {}
        for key, name in [("neon", "Neon    ·   Antigravity"), ("astra", "Astra    ·   Codex Desktop")]:
            line = ttk.Frame(box)
            line.pack(fill="x", pady=3)
            ttk.Label(line, text=name, width=25).pack(side="left")
            cb = self.boxes[key] = ttk.Combobox(line, state="readonly")
            cb.pack(side="left", fill="x", expand=True)
        actions = ttk.Frame(box)
        actions.pack(fill="x", pady=8)
        self.summary = ttk.Label(actions)
        self.summary.pack(side="left")
        for title, action in [("确认配对", self.connect), ("暂停 / 恢复", self.toggle),
                              ("解除配对", self.disconnect), ("刷新会话", self.refresh)]:
            ttk.Button(actions, text=title, command=self.guard(action)).pack(side="right", padx=3)
        ttk.Separator(box).pack(fill="x", pady=6)
        self.help = ttk.Label(box, wraplength=705, text="在 Antigravity 打开上方项目目录，选 Neon 并说一句话。回到这里刷新，选择本项目的专用 Astra。")
        self.help.pack(anchor="w", pady=4)
        tree = self.tree = ttk.Treeview(box, columns=("time", "who", "state", "msg"), show="headings",
                                       height=8, selectmode="browse")
        for col, label, width in zip(tree["columns"], ["时间", "发件方", "状态", "消息"], [130, 75, 90, 400]):
            tree.heading(col, text=label, anchor="w")
            tree.column(col, width=width, stretch=col == "msg")
        tree.pack(fill="both", expand=True, pady=5)
        tree.bind("<<TreeviewSelect>>", self.inspect)
        self.detail = tk.Text(box, height=5, wrap="word", state="disabled")
        self.detail.pack(fill="x")
        foot = ttk.Frame(box)
        foot.pack(fill="x", pady=(8, 0))
        ttk.Label(foot, text="已提交仅表示客户端接受。状态不明时核对原会话，不会自动重发。").pack(side="left")
        ttk.Button(foot, text="核对后关闭异常记录", command=self.guard(self.settle)).pack(side="right")
        self.last = None
        self.rows = {}
        self.guard(self.refresh)()
        self.tick()

    def guard(self, fn):
        def safe():
            try:
                fn()
            except Exception as e:
                messagebox.showerror("操作未完成", str(e), parent=self.root)
        return safe

    def choose(self):
        folder = filedialog.askdirectory(initialdir=self.folder)
        if not folder:
            return
        new = Path(folder).resolve()
        if not (new / ".ccbridge/mail.sqlite3").exists():
            if not messagebox.askyesno("配置项目", f"在 {new} 安装本地会话登记 hook 和空消息库？"):
                return
            neon.configure(new)
        self.folder = new
        self.directory.configure(text=str(new))
        self.last = None
        self.refresh()

    def current(self):
        selected = self.options.get("neon",{}).get(self.boxes["neon"].get())
        pair = neon.routes().get(selected)
        return pair if pair and Path(pair["folder"]) == self.folder else None

    def refresh(self):
        pair = self.current()
        if not pair:
            matches = [p for p in neon.routes().values() if Path(p["folder"]) == self.folder]
            pair = matches[0] if len(matches)==1 else None
        with closing(neon.spool(self.folder)) as db:
            self.options["neon"] = {f"{clock(t)}   {model}   {cid}": cid for cid, model, t in
                                    db.execute("SELECT * FROM seen ORDER BY stamp DESC")}
        rows = [s for s in neon.desktop_sessions(self.folder) if not neon.opus_bound(s["id"])]
        self.astra_paths = {s["id"]:s["cwd"] for s in rows}
        self.options["astra"] = {f"{s['title'][:38]}   {s['id']}   {s['cwd']}": s["id"] for s in rows}
        for key, cb in self.boxes.items():
            values = self.options[key]
            cb.configure(values=list(values))
            cb.set(next((k for k, v in values.items() if pair and pair[key] == v), ""))
        self.show()

    def selected(self, key):
        value = self.options[key].get(self.boxes[key].get())
        if not value:
            raise ValueError("请先选择 " + key.title() + " 会话")
        return value

    def astra(self):
        os.startfile("codex://threads/" + neon.uid(self.selected("astra")))

    def connect(self):
        n, a = self.selected("neon"), self.selected("astra")
        cwd = self.astra_paths[a]
        if messagebox.askyesno("核对会话", f"Neon   {n}\n{self.folder}\nAstra   {a}\n{cwd}\n允许这两条会话互发消息？"):
            neon.bind(self.folder, n, a, astra_cwd=cwd)
            self.refresh()

    def toggle(self):
        pair = self.current()
        if not pair:
            raise ValueError("当前项目尚未配对")
        def change(data):
            if data.get(pair["neon"]) != pair:
                raise ValueError("配对已变化，请刷新")
            data[pair["neon"]]["active"] = not pair["active"]
        neon.update(neon.REGISTRY, change)
        self.refresh()

    def disconnect(self):
        pair = self.current()
        if pair and messagebox.askyesno("解除配对", f"解除以下配对并保留原记录？\nNeon  {pair['neon']}\nAstra  {pair['astra']}"):
            neon.disconnect(self.folder, pair)
            self.refresh()

    def inspect(self, event=None):
        selected = self.tree.selection()
        row = self.rows.get(selected[0]) if selected else None
        self.detail.configure(state="normal")
        self.detail.delete("1.0", "end")
        if row:
            self.detail.insert("end", f"{row['id']}   {row['note']}\n{row['body']}")
        self.detail.configure(state="disabled")

    def settle(self):
        choice = self.tree.selection()
        row = self.rows.get(choice[0]) if choice else None
        pair = self.current()
        if not pair or not row or (row["neon"],row["astra"]) != (pair["neon"],pair["astra"]) or row["state"] not in ("sending", "unknown"):
            raise ValueError("请选中待核对的记录")
        if not messagebox.askyesno("结束核对", "确认已检查原会话并处理该消息？仅关闭记录并放行后续投递。"):
            return
        with closing(neon.spool(self.folder)) as db, db:
            db.execute("""UPDATE mail SET state='closed',note='用户已核对' WHERE id=?
                          AND (state='unknown' OR (state='sending' AND CAST(note AS INT) < ?))""",
                       (row["id"], time.time() - 90))
        self.show()

    def show(self):
        path = neon.STATE / "status.json"
        status = json.loads(path.read_text("utf-8")) if path.exists() else {}
        online = status.get("agentapi") and time.time() - status.get("time", 0) < 70
        self.status.configure(text=status.get("failure") or ("App 扩展在线" if online else "请打开 App 并检查扩展"))
        pair = self.current()
        with closing(neon.spool(self.folder)) as db:
            data = [dict(r) for r in neon.slot_mail(db,pair.get("slot","")).fetchmany(200)] if pair else []
            msg = "未配对"
            if pair:
                msg = "已配对" if pair["active"] else "已暂停"
                model = db.execute("SELECT model FROM seen WHERE neon=?", (pair["neon"],)).fetchone()
                if not model or "neon" not in model[0].lower():
                    msg = "请切回 Neon"
                if neon.opus_bound(pair["astra"]):
                    msg = "与 Opus 冲突，投递已停"
            self.summary.configure(text=msg)
        if data == self.last:
            return
        self.last = data
        self.rows = {r["id"]: r for r in data}
        choice = self.tree.selection()
        self.tree.delete(*self.tree.get_children())
        for r in data:
            self.tree.insert("", "end", iid=r["id"], values=(clock(r["created"]), r["sender"].title(),
                             STATES[r["state"]], " ".join(r["body"].split())[:95]))
        if choice and choice[0] in self.rows:
            self.tree.selection_set(choice[0])
        self.inspect()

    def tick(self):
        try:
            self.show()
        except Exception as e:
            self.status.configure(text=str(e)[:65])
        self.root.after(2500, self.tick)


if __name__ == "__main__":
    window = tk.Tk()
    window.withdraw()
    selected = filedialog.askdirectory(parent=window, title="选择 Neon 项目", mustexist=True)
    if selected:
        Panel(window, Path(selected))
        window.deiconify()
        window.mainloop()
    else:
        window.destroy()
