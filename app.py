"""Driver Spectator desktop controls. All network activity is opt-in."""
import asyncio
import ipaddress
from pathlib import Path
import queue
import re
import shutil
import socket
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from host import host


def install():
    folder = filedialog.askdirectory(title='Select the Assetto Corsa folder containing acs.exe')
    if not folder:
        return
    root = Path(folder)
    if not (root / 'acs.exe').is_file():
        messagebox.showerror('Assetto Corsa', 'Select the game folder containing acs.exe.')
        return
    app = Path('apps/lua/DriverSpectator')
    if (root / app).exists() and not messagebox.askyesno('Driver Spectator', 'Update the existing CSP bridge?'):
        return
    try:
        for filename in ('manifest.ini', 'DriverSpectator.lua'):
            source = Path(__file__).parent / app / filename
            target = root / app / filename
            target.parent.mkdir(exist_ok=True, parents=True)
            shutil.copyfile(source, target)
    except OSError as exc:
        messagebox.showerror('Installation failed', str(exc))
        return
    messagebox.showinfo('Bridge installed', 'Enable Driver Spectator in Content Manager’s Lua apps and restart your driving session.')


def address():
    try:
        return socket.gethostbyname(socket.gethostname())
    except OSError:
        return '127.0.0.1'


def invite(hostname, http_port):
    try:
        ipaddress.IPv4Address(hostname)
    except ValueError:
        if len(hostname) > 253 or any(not re.fullmatch(r'[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?', part)
                                     for part in hostname.split('.')):
            raise ValueError('Enter a reachable IPv4 address or hostname without a port.')
    return f'acmanager://race/online/join?ip={hostname}&httpPort={http_port}'


def main():
    window = tk.Tk()
    window.title('Driver Spectator')
    window.resizable(False, False)
    body = ttk.Frame(window, padding=20)
    body.grid()
    ttk.Label(body, text='Driver Spectator', font=('Segoe UI', 17, 'bold')).grid(row=0, column=0, sticky='w')
    ttk.Button(body, text='Install CSP bridge…', command=install).grid(row=0, column=1, sticky='e')
    fields = []
    for row, (label, initial) in enumerate([
        ('Server name', 'Team practice'), ('Address for teammates', address()),
        ('Password (optional)', ''), ('Game port · TCP + UDP', '9750'), ('HTTP port · TCP', '9830')
    ], 1):
        ttk.Label(body, text=label).grid(row=row, column=0, sticky='w', pady=6)
        entry = ttk.Entry(body, width=36, show='*' if row == 3 else '')
        entry.grid(row=row, column=1, sticky='ew')
        entry.insert(0, initial)
        fields.append(entry)
    ttk.Label(body, text='For internet access, use a shared VPN address or forward both ports\n'
              'and enter your public address. Hosting listens on all IPv4 interfaces.',
              justify='left').grid(row=6, columnspan=2, pady=9, sticky='w')
    status = tk.StringVar(value='Stopped')
    ttk.Label(body, textvariable=status, wraplength=460).grid(row=7, columnspan=2, sticky='w', pady=10)
    link = tk.StringVar()
    ttk.Entry(body, textvariable=link, width=67, state='readonly').grid(row=8, columnspan=2, sticky='ew')
    events = queue.SimpleQueue()
    stop = threading.Event()
    running = False

    def worker(args):
        try:
            asyncio.run(host(*args, stop, lambda msg: events.put(('status', msg))))
        except Exception as exc:
            events.put(('ended', str(exc)))
        else:
            events.put(('ended', 'Stopped'))

    def toggle():
        nonlocal running
        if running:
            stop.set()
            start.configure(state='disabled')
            return
        name, hostname, password, game, http = [field.get() for field in fields]
        try:
            game, http = int(game), int(http)
            if game == http or not all(1024 <= p <= 65535 for p in (game, http)):
                raise ValueError('Choose two different ports from 1024 to 65535.')
            if not name.strip() or len(name) > 60 or len(password.encode()) > 255:
                raise ValueError('Use a name of 1–60 characters and a password up to 255 UTF-8 bytes.')
            link.set(invite(hostname.strip(), http))
        except ValueError as exc:
            messagebox.showerror('Check settings', str(exc))
            return
        running = True
        stop.clear()
        status.set('Starting…')
        for field in fields:
            field.configure(state='disabled')
        start.configure(text='Stop hosting')
        settings = (name.strip(), password, game, http)
        threading.Thread(target=worker, args=(settings,)).start()

    def refresh():
        nonlocal running
        while not events.empty():
            event, message = events.get()
            status.set(message)
            if event == 'ended':
                running = False
                start.configure(text='Start hosting', state='normal')
                link.set('')
                copy.configure(state='disabled')
                for field in fields:
                    field.configure(state='normal')
            else:
                copy.configure(state='normal')
        window.after(100, refresh)

    def copy_link():
        window.clipboard_clear()
        window.clipboard_append(link.get())

    def close():
        stop.set()
        window.destroy()

    start = ttk.Button(body, text='Start hosting', command=toggle)
    start.grid(row=9, column=0, pady=(16, 0), sticky='w')
    copy = ttk.Button(body, text='Copy join link', state='disabled', command=copy_link)
    copy.grid(row=9, column=1, pady=(16, 0), sticky='e')
    window.protocol('WM_DELETE_WINDOW', close)
    refresh()
    window.mainloop()


if __name__ == '__main__':
    main()
