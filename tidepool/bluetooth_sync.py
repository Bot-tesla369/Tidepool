"""Perfil RFCOMM de Tidepool sobre el BlueZ de Fedora."""
from __future__ import annotations

import logging
import socket
import sqlite3
from contextlib import closing
from queue import Empty, SimpleQueue
from time import monotonic
from threading import Thread

from PyQt6.QtCore import QObject, pyqtSignal

from .sync import Exchange, SERVICE_UUID, encode, read_frame

PROFILE_PATH = "/app/tidepool/SyncProfile"
PROFILE_XML = """
<node><interface name="org.bluez.Profile1">
<method name="Release"/>
<method name="NewConnection">
  <arg type="o" direction="in"/><arg type="h" direction="in"/><arg type="a{sv}" direction="in"/>
</method>
<method name="RequestDisconnection"><arg type="o" direction="in"/></method>
</interface></node>
"""


class BluetoothSync(QObject):
    devices_changed = pyqtSignal(object)
    status_changed = pyqtSignal(str)
    data_received = pyqtSignal(object)

    def __init__(self, db, parent=None):
        super().__init__(parent)
        self.db = db
        self.peer = db.get("bluetooth_peer", "")
        self.devices = {}
        self.status = "Bluetooth desactivado en Tidepool"
        self._commands = SimpleQueue()
        self._thread = None
        self._worker = None
        self._client = None
        self.devices_changed.connect(self._store_devices)
        self.status_changed.connect(self._store_status)
        if self.peer:
            self.refresh()

    def _store_devices(self, devices):
        self.devices = devices

    def _store_status(self, status):
        self.status = status

    def refresh(self):
        if self._thread is None or not self._thread.is_alive():
            self._thread = Thread(target=self._run, args=(self.db.path,), daemon=True)
            self._thread.start()
        self._commands.put(self.peer)

    def select(self, address):
        self.db.set("bluetooth_peer", address)
        self.peer = address
        self.refresh()

    def close(self):
        self._commands.put(None)
        if self._thread is not None:
            self._thread.join(timeout=2)

    def _run(self, path):
        try:
            from gi.repository import Gio, GLib
        except ImportError:
            self.status_changed.emit("Falta python3-gobject para Bluetooth")
            return

        context = GLib.MainContext.new()
        context.push_thread_default()
        loop = GLib.MainLoop.new(context, False)
        source = GLib.timeout_source_new(200)
        selected = ""
        registered = False
        retry_at = 0.0

        def call(object_path, interface, method, parameters=None):
            return bus.call_sync("org.bluez", object_path, interface, method, parameters, None,
                                 Gio.DBusCallFlags.NONE, 1500, None)

        def close_client():
            client, self._client = self._client, None
            if client is not None:
                try:
                    client.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass

        def request(_bus, _sender, _object, _interface, method, params, invocation):
            nonlocal registered
            if _sender != bluez_owner():
                invocation.return_dbus_error("org.bluez.Error.Rejected", "Emisor no autorizado")
                return
            if method in ("Release", "RequestDisconnection"):
                close_client()
                if method == "Release":
                    registered = False
                invocation.return_value(None)
                return
            device, handle, _properties = params.unpack()
            address = device.rsplit("/", 1)[-1].removeprefix("dev_").replace("_", ":")
            if not selected or address != selected or (self._worker and self._worker.is_alive()):
                invocation.return_dbus_error("org.bluez.Error.Rejected", "Equipo no seleccionado o conexión ocupada")
                return
            descriptors = invocation.get_message().get_unix_fd_list()
            if descriptors is None:
                invocation.return_dbus_error("org.bluez.Error.Rejected", "Conexión sin descriptor")
                return
            try:
                client = socket.socket(fileno=descriptors.get(handle))
                client.setblocking(True)
                client.settimeout(20)
            except (OSError, GLib.Error) as error:
                invocation.return_dbus_error("org.bluez.Error.Rejected", str(error))
                return
            self._client = client
            self._worker = Thread(target=self._serve, args=(path, client), daemon=True)
            self._worker.start()
            invocation.return_value(None)

        def bluez_owner():
            try:
                return bus.call_sync(
                    "org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus", "GetNameOwner",
                    GLib.Variant("(s)", ("org.bluez",)), None, Gio.DBusCallFlags.NONE, 1000, None
                ).unpack()[0]
            except GLib.Error:
                return None

        def configure(*_):
            nonlocal selected, registered, retry_at
            try:
                desired = self._commands.get_nowait()
            except Empty:
                if not selected or registered or monotonic() < retry_at:
                    return GLib.SOURCE_CONTINUE
                desired = selected
            if desired is None:
                loop.quit()
                return GLib.SOURCE_REMOVE
            if desired != selected:
                close_client()
            selected = desired
            try:
                devices = {}
                objects, = call("/", "org.freedesktop.DBus.ObjectManager", "GetManagedObjects").unpack()
                for interfaces in objects.values():
                    device = interfaces.get("org.bluez.Device1", {})
                    if device.get("Paired") and device.get("Address"):
                        devices[device["Address"]] = device.get("Alias") or device["Address"]
                self.devices_changed.emit(devices)
                if selected and not registered:
                    # BlueZ reserva un canal RFCOMM al recibir Channel=0.
                    # Un UUID personalizado sin Channel se anuncia sin canal de datos.
                    options = {"Name": GLib.Variant("s", "Tidepool"), "Role": GLib.Variant("s", "server"),
                               "Channel": GLib.Variant("q", 0),
                               "RequireAuthentication": GLib.Variant("b", True)}
                    call("/org/bluez", "org.bluez.ProfileManager1", "RegisterProfile",
                         GLib.Variant("(osa{sv})", (PROFILE_PATH, SERVICE_UUID, options)))
                    registered = True
                elif not selected and registered:
                    call("/org/bluez", "org.bluez.ProfileManager1", "UnregisterProfile",
                         GLib.Variant("(o)", (PROFILE_PATH,)))
                    registered = False
                if not selected:
                    self.status_changed.emit("Bluetooth desactivado en Tidepool")
                elif self._worker is None or not self._worker.is_alive():
                    self.status_changed.emit("Esperando al teléfono por Bluetooth")
            except GLib.Error as error:
                retry_at = monotonic() + 10
                self.status_changed.emit("BlueZ no está disponible o no aceptó el perfil Bluetooth")
                logging.warning("Tidepool Bluetooth: %s", error.message)
            return GLib.SOURCE_CONTINUE

        def bluez_changed(*args):
            nonlocal registered
            name, old, new = args[5].unpack()
            if name == "org.bluez" and old != new:
                registered = False
                close_client()
                if new and selected:
                    self._commands.put(selected)

        try:
            address = Gio.dbus_address_get_for_bus_sync(Gio.BusType.SYSTEM, None)
            flags = Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT | Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION
            bus = Gio.DBusConnection.new_for_address_sync(address, flags, None, None)
            node = Gio.DBusNodeInfo.new_for_xml(PROFILE_XML)
            registration = bus.register_object(PROFILE_PATH, node.interfaces[0], request, None, None)
            subscription = bus.signal_subscribe(
                "org.freedesktop.DBus", "org.freedesktop.DBus", "NameOwnerChanged", "/org/freedesktop/DBus",
                "org.bluez", Gio.DBusSignalFlags.NONE, bluez_changed
            )
            source.set_callback(configure)
            source.attach(context)
            loop.run()
            close_client()
            bus.signal_unsubscribe(subscription)
            bus.unregister_object(registration)
            bus.close_sync(None)
        except GLib.Error as error:
            self.status_changed.emit("No se pudo acceder a BlueZ")
            logging.warning("Tidepool Bluetooth: %s", error.message)
        finally:
            source.destroy()
            context.pop_thread_default()

    def _serve(self, path, client):
        try:
            with client, client.makefile("rb") as stream, closing(sqlite3.connect(path)) as conn:
                conn.row_factory = sqlite3.Row
                conn.execute("PRAGMA foreign_keys=ON")
                exchange = Exchange(conn)
                connected = False
                while True:
                    response, _ = exchange.respond(read_frame(stream))
                    if exchange.changed:
                        self.data_received.emit(exchange.changed)
                    client.sendall(encode(response) + b"\n")
                    if not connected:
                        self.status_changed.emit("Sincronización Bluetooth activa")
                        connected = True
        except (EOFError, OSError):
            self.status_changed.emit("Esperando al teléfono por Bluetooth")
        except (ValueError, sqlite3.Error) as error:
            self.status_changed.emit("No se pudo terminar el intercambio Bluetooth")
            logging.warning("Tidepool Bluetooth: %s", error)
