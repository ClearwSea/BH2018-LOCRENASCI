"""Lifecycle adapter for an extracted stage; Android host integration is separate."""
import importlib
import sys
import threading
import socket
import io
import select
import time
from pathlib import Path


class Runtime:
    def __init__(self, stage, state_file, password, http_port=9180, game_port=21019,
                 module_context=None, *, cached_sdk_identity=None):
        stage = Path(stage).resolve()
        state_file = Path(state_file).resolve()
        if not password:
            raise ValueError('a local account password is required')
        if not (stage / 'tools/fixtures/data/baked24.unity3d').is_file():
            raise ValueError('stage is incomplete')
        for name in ('handshake24', 'game24', 'server24', 'proto24'):
            module = sys.modules.get(name)
            if module and not Path(module.__file__).resolve().is_relative_to(stage / 'tools'):
                raise RuntimeError('server modules belong to another runtime stage')
        sys.path.insert(0, str(stage / 'tools'))
        handshake = importlib.import_module('handshake24')
        game = importlib.import_module('game24')
        if callable(module_context):
            module_context = module_context(stage)
        self.http = handshake.create_server(http_port, password, game_port, state_path=state_file,
                                            cached_sdk_identity=cached_sdk_identity)
        try:
            # The caller owns provider construction. Omitting it leaves the
            # existing game handlers without native catalog-backed features.
            self.game = game.create_game(game_port, self.http.accounts, module_context)
        except BaseException:
            self.http.server_close()
            raise
        self.http.game_port = self.game.server_address[1]
        self._stopping = threading.Event()
        stopping = self._stopping
        class InterruptibleReader(io.RawIOBase):
            def __init__(self, connection):
                self.connection = connection
            def readable(self):
                return True
            def readinto(self, buffer):
                while not stopping.is_set():
                    ready, _, _ = select.select([self.connection], [], [], 0.2)
                    if ready:
                        return self.connection.recv_into(buffer)
                return 0
        def interruptible(handler):
            class InterruptibleHandler(handler):
                def setup(self):
                    super().setup()
                    self.rfile.close()
                    self.rfile = io.BufferedReader(InterruptibleReader(self.connection))
            return InterruptibleHandler
        self.http.RequestHandlerClass = interruptible(self.http.RequestHandlerClass)
        self.game.RequestHandlerClass = interruptible(self.game.RequestHandlerClass)
        # Track accepted sessions so shutdown can drain every save writer.
        self._connections = set()
        self._connection_lock = threading.Lock()
        original_process = self.game.process_request
        original_close = self.game.close_request
        def process_request(request, address):
            with self._connection_lock:
                self._connections.add(request)
            try:
                original_process(request, address)
            except BaseException:
                with self._connection_lock:
                    self._connections.discard(request)
                raise
        def close_request(request):
            try:
                original_close(request)
            finally:
                with self._connection_lock:
                    self._connections.discard(request)
        self.game.process_request = process_request
        self.game.close_request = close_request
        self.game.daemon_threads = False
        self.threads = [threading.Thread(target=s.serve_forever, daemon=True) for s in (self.http, self.game)]
        if module_context and 'grant_reward' in module_context:
            from modules24.battle_lab24 import clear_session
            from modules24.gm_mailbox24 import Mailbox
            mailbox = Mailbox(state_file.parent.parent / 'gm-mailbox', self.http.accounts.state,
                              module_context, stage / 'docs/native-catalog.json', self.game.push)
            clear_session(mailbox.account, module_context)
            def poll_mailbox():
                next_expiry_check = 0
                while not self._stopping.wait(0.07):
                    try:
                        now = time.monotonic()
                        if now >= next_expiry_check:
                            clear_session(mailbox.account, module_context, expired_only=True)
                            next_expiry_check = now + 1
                        mailbox.poll()
                    except Exception:
                        import logging
                        logging.exception('OPEN GM mailbox polling failed')
            self.threads.append(threading.Thread(target=poll_mailbox, daemon=True))
        self.running = False

    def start(self):
        if self.running:
            raise RuntimeError('already started')
        for thread in self.threads:
            thread.start()
        self.running = True
        return {'http': self.http.server_address, 'game': self.game.server_address}

    def stop(self):
        if self.running:
            self._stopping.set()
            self.http.shutdown()
            self.game.shutdown()
            with self._connection_lock:
                for connection in tuple(self._connections):
                    try:
                        connection.shutdown(socket.SHUT_RDWR)
                    except OSError:
                        pass
            for thread in self.threads:
                thread.join()
            self.running = False
        self.http.server_close()
        self.game.server_close()
