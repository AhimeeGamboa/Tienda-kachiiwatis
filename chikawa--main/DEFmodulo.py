import threading
import tkinter as tk
from pathlib import Path
from tkinter import ttk, messagebox

import matplotlib.pyplot as plt
import pandas as pd
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg

from cliente_tcp import ClienteTCP, ErrorRed, ErrorServidor

try:
    from playsound3 import playsound
except ImportError:          
    playsound = None

RUTA_PROYECTO = Path(__file__).resolve().parent
RUTA_AUDIO = RUTA_PROYECTO / "audio"

cliente = ClienteTCP()

AUDIOS = {
    "Usagi": "usagi.mp3", "Hachiware": "hachiware.mp3", "Chiikawa": "chiikawa.mp3",
    "Momonga": "momonga.mp3", "Kuri Manju": "Kurimanju.mp3", "Rakko": "rakko.mp3",
}


def _error_red(e):
    messagebox.showerror("Error de red", f"{e}\n\n¿Está corriendo servidor_tcp.py?")


def _sonar(nombre):
    archivo = AUDIOS.get(nombre)
    if playsound and archivo:
        threading.Thread(target=lambda: playsound(str(RUTA_AUDIO / archivo)), daemon=True).start()


def ventana_registrar():
    try:
        productos = cliente.productos()
    except (ErrorRed, ErrorServidor) as e:
        return _error_red(e)

    win = tk.Toplevel()
    win.title("Registrar Venta")
    win.geometry("350x250")
    win.configure(bg="khaki")
    tk.Label(win, text="Selecciona un producto:", font=("Arial", 12), bg="khaki").pack(pady=10)

    opciones = [c["nombre"] for c in productos]
    seleccion = tk.StringVar(value=opciones[0])
    ttk.OptionMenu(win, seleccion, opciones[0], *opciones).pack(pady=5)

    def registrar():
        nombre = seleccion.get()
        try:
            cliente.registrar(nombre)
        except (ErrorRed, ErrorServidor) as e:
            return _error_red(e)
        messagebox.showinfo("Venta Registrada", f"✔ Venta: {nombre}")
        win.destroy()
        _sonar(nombre)

    ttk.Button(win, text="Registrar", command=registrar).pack(pady=20)


def ventana_mostrar():
    try:
        resumen = cliente.resumen()
    except (ErrorRed, ErrorServidor) as e:
        return _error_red(e)
    if not resumen:
        messagebox.showwarning("Sin ventas", "No hay ventas registradas.")
        return

    tabla = pd.DataFrame(resumen).set_index("nombre")[["cantidad", "precio_unit", "total"]]
    win = tk.Toplevel()
    win.title("Lista de Ventas")
    win.geometry("400x350")
    win.configure(bg="peach puff")
    txt = tk.Text(win, width=50, height=15)
    txt.pack(pady=10)
    txt.insert(tk.END, "✦ Lista de Ventas Agrupadas ✦\n\n")
    txt.insert(tk.END, tabla.to_string())
    txt.config(state="disabled")


def ventana_total():
    try:
        t = cliente.total()
        hay_ventas = bool(cliente.ventas())
    except (ErrorRed, ErrorServidor) as e:
        return _error_red(e)
    if not hay_ventas:
        messagebox.showwarning("Sin ventas", "No hay ventas registradas.")
        return
    messagebox.showinfo("Total de Ventas",
                        f"Subtotal: ${t['subtotal']:.2f}\n"
                        f"Descuento: ${t['descuento']:.2f}\n"
                        f"Total: ${t['total']:.2f}")


def ventana_grafica():
    try:
        resumen = cliente.resumen()
    except (ErrorRed, ErrorServidor) as e:
        return _error_red(e)
    if not resumen:
        messagebox.showwarning("Sin ventas", "No hay ventas para graficar.")
        return

    win = tk.Toplevel()
    win.title("Gráfica de Ventas")
    win.geometry("600x400")
    figura = plt.Figure(figsize=(6, 4))
    ax = figura.add_subplot(111)
    ax.pie([r["total"] for r in resumen], labels=[r["nombre"] for r in resumen],
           autopct='%1.1f%%', startangle=90,
           colors=['mistyrose', 'steelblue', 'palegreen', 'mediumpurple', 'khaki', 'cornsilk'])
    ax.set_title("Ventas por Producto")
    canvas = FigureCanvasTkAgg(figura, master=win)
    canvas.draw()
    canvas.get_tk_widget().pack()


def ventana_eliminar():
    try:
        ventas = cliente.ventas()
    except (ErrorRed, ErrorServidor) as e:
        return _error_red(e)
    if not ventas:
        messagebox.showwarning("Sin ventas", "No hay ventas registradas.")
        return

    win = tk.Toplevel()
    win.title("Eliminar Venta")
    win.geometry("400x300")
    win.configure(bg="cornflower blue")
    tk.Label(win, text="Selecciona una venta a eliminar:", font=("Arial", 12), bg="cornflower blue").pack(pady=10)
    lista = tk.Listbox(win, width=50, height=10)
    lista.pack()
    for i, v in enumerate(ventas):
        lista.insert(tk.END, f"{i+1}. {v['nombre']} — ${v['precio']}")

    def eliminar():
        seleccion = lista.curselection()
        if not seleccion:
            return messagebox.showerror("Error", "Debes seleccionar una venta.")
        try:
            cliente.eliminar(seleccion[0])
        except (ErrorRed, ErrorServidor) as e:
            return _error_red(e)
        messagebox.showinfo("Eliminado", "Venta eliminada correctamente.")
        win.destroy()

    ttk.Button(win, text="Eliminar", command=eliminar).pack(pady=15)

