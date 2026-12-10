import tkinter as tk
from tkinter import messagebox

from go2_mvp.ui import PatrolApp


def main() -> None:
    root = tk.Tk()
    PatrolApp(root)
    root.mainloop()


if __name__ == "__main__":
    try:
        main()
    except tk.TclError as error:
        messagebox.showerror("启动失败", f"无法启动 Windows 图形界面：{error}")
