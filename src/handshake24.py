"""Loopback handshake fixture with JSON and SEA 2.4 protobuf payloads."""
import argparse
import hmac
import json
import os
import logging
import threading
import secrets
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from game24 import create_game

from proto24 import COMMANDS, decode, encode
from server24 import AccountState, DEFAULT_STATE_PATH, account_uid

PROTOBUF = "application/x-protobuf"
DISPATCH_PORT = 9180
GAME_PORT = 21019
DATA_VERSION_PATH = "/data/android_compressed/DataVersion.unity3d"
DATA_VERSION_FIXTURE = Path(__file__).with_name("fixtures") / "DataVersion.unity3d"


class Handshake:
    def __init__(self, fixture_key, accounts):
        self.fixture_key = fixture_key
        self.accounts = accounts
        self.sessions = {}

    def execute(self, command, body, port):
        request, response = COMMANDS[command]
        if type(body.get("cmd_id")) is not int or body["cmd_id"] != request:
            return HTTPStatus.BAD_REQUEST, {"error": "unexpected command ID"}
        result = {"cmd_id": response}
        if command == "GetDispatch":
            result.update(host="127.0.0.1", port=port)
        elif command == "GetPlayerToken":
            key = body.get("fixture_key")
            if not isinstance(key, str) or not hmac.compare_digest(key.encode(), self.fixture_key.encode()):
                return HTTPStatus.UNAUTHORIZED, {"error": "invalid fixture key"}
            token = secrets.token_urlsafe(24)
            uid = self.accounts.uid
            self.sessions[token] = (uid, False)
            result.update(token=token, uid=uid)
        else:
            token = body.get("token")
            session = self.sessions.get(token) if isinstance(token, str) else None
            uid = self.accounts.uid
            if session is None or session[0] != uid:
                return HTTPStatus.UNAUTHORIZED, {"error": "invalid fixture token"}
            if command == "PlayerLogin":
                self.sessions[token] = (uid, True)
                result.update(uid=uid)
            elif not session[1]:
                return HTTPStatus.CONFLICT, {"error": "PlayerLogin required"}
            else:
                result.update(player={"uid": uid, "nickname": "Local fixture"})
        return HTTPStatus.OK, result


class Accounts:
    def __init__(self, password, state_path=None, *, cached_sdk_identity=None):
        self.state = AccountState(state_path, persist_migration=True)
        self.password = password
        self._credentials = (cached_sdk_identity
                             if cached_sdk_identity and cached_sdk_identity[0] == self.uid else None)

    @property
    def uid(self):
        with self.state.lock:
            return account_uid(self.state.data)

    def credentials(self):
        with self.state.lock:
            uid = self.uid
            if self._credentials is None or self._credentials[0] != uid:
                self._credentials = (uid, secrets.token_urlsafe(32))
            return self._credentials

    @property
    def token(self):
        return self.credentials()[1]

    def valid(self, token, expected_uid=None):
        uid, active_token = self.credentials()
        return ((expected_uid is None or uid == expected_uid) and
                isinstance(token, str) and hmac.compare_digest(token.encode(), active_token.encode()))


class Handler(BaseHTTPRequestHandler):
    def log_request(self, code="-", size="-"):
        logging.info("HTTP %s %s %s", self.command, urlsplit(self.path).path, code)

    def sdk(self):
        url = urlsplit(self.path)
        route = url.path.removeprefix("/account")
        if route not in ("/sdk/login", "/sdk/token_login", "/sdk/get_user_info_by_token"):
            return False
        try:
            params = dict(parse_qs(url.query))
            if self.command == "POST":
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 <= length <= 8192:
                    raise ValueError("invalid length")
                raw = self.rfile.read(length)
                if self.headers.get_content_type() == "application/json":
                    body = json.loads(raw)
                    if not isinstance(body, dict):
                        raise ValueError("expected object")
                    params.update({k: [v] for k, v in body.items()})
                else:
                    params.update(parse_qs(raw.decode()))
            logging.info("SDK %s fields=%s", route, sorted(params))
            accounts = self.server.accounts
            # All SDK identities intentionally resolve to the same offline account.
            uid, token = accounts.credentials()
            data = {"uid": str(uid), "token": token, "name": "local",
                    "email": "github.com/ClearwSea", "is_email_verify": 1,
                    "mobile": "123*******0", "is_mobile_verify": 1,
                    "is_realname_verify": 1, "realname": "琪亚娜",
                    "identity_card": "110101199812071234"}
            self.respond(200, {"retcode": 0, "message": "OK", "data": data})
        except ValueError:
            self.respond(400, {"error": "invalid SDK request"})
        return True

    def do_GET(self):
        if self.sdk():
            return
        path = urlsplit(self.path).path
        host, port = self.server.server_address
        base_url = f"http://{host}:{port}"
        region_payload = {
            "retcode": 0,
            "gateway": {"ip": host, "port": self.server.game_port},
            "asset_boundle_url": base_url,
            "account_url": base_url + "/account",
            "account_url_backup": base_url + "/account",
            "oaserver_url": base_url,
            "ext": {
                "is_xxxx": 0,
                "forbid_new_user": 0,
                "forbid_recharge": 0,
                "recharge_max_limit": 0,
                "data_use_asset_boundle": "",
                "res_use_asset_boundle": "",
                "forbid_risk_data": 0,
                "show_version_text": 0,
                "ex_res_server_url": base_url,
                "ex_res_filename": "",
                "ex_res_video_path": "",
                "ex_res_buff_size": 0,
                "ex_res_version_code": "",
                "forbid_report_net_err": 0,
                "update_streaming_asb": 0,
                "streaming_asb_check_crc": 0,
                "streaming_asb_switch": 0,
            },
        }
        if path == "/dispatch/global":
            # Phase 2 patch at 0x2fb3364 overrides both global (0x137323c) and region (0x1372d14) URL formatting.
            result = {
                **region_payload,
                "region_list": [{
                    "name": "local", "title": "Local SEA 2.4",
                    "dispatch_url": f"{base_url}/dispatch/region",
                }],
            }
        elif path == "/dispatch/region":
            result = region_payload
        elif path == "/data/android_compressed/baked24.unity3d":
            self.send_payload(HTTPStatus.OK, self.server.baked_data, "application/octet-stream")
            return
        elif path == DATA_VERSION_PATH:
            self.send_payload(HTTPStatus.OK, self.server.data_version, "application/octet-stream")
            return
        else:
            self.respond(HTTPStatus.NOT_FOUND, {"error": "unknown fixture route"})
            return
        self.respond(HTTPStatus.OK, result)

    def do_POST(self):
        if self.sdk():
            return
        command = self.path.removeprefix("/")
        binary = self.headers.get_content_type() == PROTOBUF
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 <= length <= 4096 or (binary and "Content-Length" not in self.headers):
                raise ValueError("invalid body size")
            payload = self.rfile.read(length)
            if len(payload) != length:
                raise ValueError("truncated body")
            if command not in COMMANDS:
                self.respond(HTTPStatus.NOT_FOUND, {"error": "unknown fixture route"})
                return
            if binary:
                self.protobuf_request(command, payload)
                return
            body = json.loads(payload)
            if not isinstance(body, dict):
                raise ValueError("expected JSON object")
        except ValueError:
            if binary:
                self.send_payload(HTTPStatus.BAD_REQUEST, b"", PROTOBUF)
            else:
                self.respond(HTTPStatus.BAD_REQUEST, {"error": "invalid request body"})
            return
        self.respond(*self.server.handshake.execute(command, body, self.server.server_port))

    def protobuf_request(self, command, payload):
        request = decode(command + "Req", payload)
        body = {"cmd_id": int(self.headers.get("X-Command-ID", "0"))}
        if command == "GetPlayerToken":
            body["fixture_key"] = request.get("account_token")
        elif command in ("PlayerLogin", "GetMainData"):
            scheme, _, token = self.headers.get("Authorization", "").partition(" ")
            if scheme.lower() == "bearer":
                body["token"] = token
        status, result = self.server.handshake.execute(command, body, self.server.server_port)
        if status != HTTPStatus.OK:
            self.send_payload(status, b"", PROTOBUF)
            return
        if command == "GetDispatch":
            fields = {}
        elif command == "GetPlayerToken":
            fields = {"retcode": 0, "uid": result["uid"], "token": result["token"]}
        elif command == "PlayerLogin":
            fields = {"retcode": 0}
        else:
            fields = {"retcode": 0, "nickname": result["player"]["nickname"]}
        self.send_payload(status, encode(command + "Rsp", fields), PROTOBUF, result["cmd_id"])

    def respond(self, status, result):
        self.send_payload(status, json.dumps(result).encode("utf-8"), "application/json")

    def send_payload(self, status, payload, content_type, cmd_id=None):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(payload)))
        if cmd_id is not None:
            self.send_header("X-Command-ID", str(cmd_id))
        self.end_headers()
        self.wfile.write(payload)


def create_server(port=0, fixture_key=None, game_port=GAME_PORT, *, state_path=None,
                  cached_sdk_identity=None):
    data_version = DATA_VERSION_FIXTURE.read_bytes()
    baked_data = (DATA_VERSION_FIXTURE.parent / "data" / "baked24.unity3d").read_bytes()
    key = fixture_key or secrets.token_urlsafe(24)
    accounts = Accounts(key, state_path, cached_sdk_identity=cached_sdk_identity)
    handshake = Handshake(key, accounts)
    server = HTTPServer(("127.0.0.1", port), Handler)
    server.baked_data = baked_data
    server.data_version = data_version
    server.handshake = handshake
    server.accounts = accounts
    server.game_port = game_port
    return server


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=DISPATCH_PORT)
    parser.add_argument("--game-port", type=int, default=GAME_PORT)
    parser.add_argument("--state-path", type=Path, default=DEFAULT_STATE_PATH,
                        help="runtime account JSON (default: work/bridge24-account.json)")
    parser.add_argument("--native-catalog", type=Path, help="2.4 donor APK for equipment metadata")
    args = parser.parse_args()
    module_context = {}
    if args.native_catalog:
        from modules24.native_metadata import load, verify_stage_signature, stage_sync
        from modules24.battle_stage import load_compat_stage_provider
        (module_context['metadata'], module_context['stage_config'],
         module_context['stage_available'], module_context['stage_plan'],
         module_context['stage_settle'], module_context['stage_preflight']) = load_compat_stage_provider(args.native_catalog)
        from modules24.avatar_equip import load_growth_catalog
        module_context['growth_catalog'] = load_growth_catalog(args.native_catalog)
        module_context['stage_verify_signature'] = verify_stage_signature
        from modules24.native_missions import load as load_missions
        module_context.update(load_missions(args.native_catalog))
        def combined_stage_sync(state):
            from modules24.economy_gacha import mission_data
            return stage_sync(state) + mission_data(state, b'', module_context)
        module_context['stage_sync'] = combined_stage_sync
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    with (create_server(args.port, os.getenv("SEA24_LOCAL_PASSWORD"), args.game_port,
                        state_path=args.state_path) as server,
          create_game(args.game_port, server.accounts, module_context) as game):
        server.game_port = game.server_address[1]
        threading.Thread(target=game.serve_forever, daemon=True).start()
        print(f"Fixture at http://127.0.0.1:{server.server_port}", flush=True)

        if not os.getenv("SEA24_LOCAL_PASSWORD"):
            print(f"Fixture key {server.handshake.fixture_key}", flush=True)
        server.serve_forever()
