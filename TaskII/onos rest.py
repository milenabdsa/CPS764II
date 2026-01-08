import json
import sys
import time
from typing import Any, Dict, Optional, Tuple

import requests
from requests.auth import HTTPBasicAuth

ONOS_BASE = "http://127.0.0.1:8181/onos/v1"
AUTH = HTTPBasicAuth("onos", "rocks")
TIMEOUT = 10


def req(method: str, path: str, payload: Optional[Dict[str, Any]] = None) -> Tuple[int, Any]:
    url = f"{ONOS_BASE}{path}"
    headers = {"Content-Type": "application/json"}
    r = requests.request(
        method=method,
        url=url,
        auth=AUTH,
        headers=headers,
        data=json.dumps(payload) if payload is not None else None,
        timeout=TIMEOUT,
    )
    try:
        data = r.json()
    except Exception:
        data = r.text
    return r.status_code, data


def pretty(title: str, obj: Any):
    print("\n" + "=" * 80)
    print(title)
    print("=" * 80)
    print(json.dumps(obj, indent=2) if isinstance(obj, (dict, list)) else obj)


def get_devices():
    code, data = req("GET", "/devices")
    return code, data


def get_hosts():
    code, data = req("GET", "/hosts")
    return code, data


def get_intents():
    code, data = req("GET", "/intents")
    return code, data


def get_flows_global():
    # Algumas versões têm /flows global. Outras exigem /flows/{deviceId}
    code, data = req("GET", "/flows")
    return code, data


def get_flows_by_device(device_id: str):
    code, data = req("GET", f"/flows/{device_id}")
    return code, data


def count_from_list_response(data: Any, key_candidates=("devices", "hosts", "intents", "flows")) -> int:
    if isinstance(data, dict):
        for k in key_candidates:
            if k in data and isinstance(data[k], list):
                return len(data[k])
    return -1  # desconhecido


def set_app_active(app_name: str, active: bool) -> Tuple[int, Any]:
    # Endpoint comum em várias versões:
    # POST /applications/{app}/active
    # POST /applications/{app}/deactive
    suffix = "active" if active else "deactive"
    return req("POST", f"/applications/{app_name}/{suffix}")


def flush_intents() -> Tuple[int, Any]:
    # Em várias versões: DELETE /intents limpa todos
    return req("DELETE", "/intents")


def create_intent(payload: Dict[str, Any]) -> Tuple[int, Any]:
    # Em várias versões: POST /intents
    return req("POST", "/intents", payload)


def best_effort_flow_count(devices_data: Any) -> Tuple[int, str]:
    """
    Tenta contar flows:
    1) /flows global
    2) soma /flows/{deviceId}
    """
    code, flows = get_flows_global()
    if code == 200:
        c = count_from_list_response(flows, key_candidates=("flows",))
        return c, "global:/flows"

    # tenta por device
    total = 0
    used = 0
    if isinstance(devices_data, dict) and "devices" in devices_data and isinstance(devices_data["devices"], list):
        for d in devices_data["devices"]:
            dev_id = d.get("id")
            if not dev_id:
                continue
            c2, data2 = get_flows_by_device(dev_id)
            if c2 == 200:
                cnt = count_from_list_response(data2, key_candidates=("flows",))
                if cnt >= 0:
                    total += cnt
                    used += 1
    if used > 0:
        return total, "per-device:/flows/{deviceId} (soma)"
    return -1, "não foi possível contar flows (endpoint diferente)"


def print_snapshot(tag: str):
    d_code, devices = get_devices()
    h_code, hosts = get_hosts()
    i_code, intents = get_intents()
    flows_cnt, flows_mode = best_effort_flow_count(devices if isinstance(devices, dict) else {})

    pretty(f"[{tag}] DEVICES (status {d_code})", devices)
    pretty(f"[{tag}] HOSTS (status {h_code})", hosts)
    pretty(f"[{tag}] INTENTS (status {i_code})", intents)

    print("\n" + "-" * 80)
    print(f"[{tag}] RESUMO")
    print(f"devices_total = {count_from_list_response(devices, ('devices',))}")
    print(f"hosts_total   = {count_from_list_response(hosts, ('hosts',))}")
    print(f"intents_total = {count_from_list_response(intents, ('intents',))}")
    print(f"flows_total   = {flows_cnt} (modo: {flows_mode})")
    print("-" * 80)


def main():
    print("Task 2 - ONOS REST Interface (refaz Task 1 via REST)")
    print("Credenciais default: onos / rocks")
    print("ONOS_BASE =", ONOS_BASE)

    # 1) Diagnóstico: ONOS responde?
    code, devices = get_devices()
    if code != 200:
        pretty("ERRO: não consegui acessar /devices. Verifique ONOS e porta 8181.", devices)
        print("\nDica: teste manualmente:")
        print("curl -u onos:rocks http://127.0.0.1:8181/onos/v1/devices")
        sys.exit(1)

    # Snapshot inicial
    print_snapshot("INICIAL (antes dos cenários)")

    # =========================
    # CENÁRIO 1: sem Reactive Forwarding
    # =========================
    pretty("CENÁRIO 1: Desativando Reactive Forwarding (org.onosproject.fwd)", {})
    code, resp = set_app_active("org.onosproject.fwd", active=False)
    pretty(f"POST /applications/org.onosproject.fwd/deactive -> status {code}", resp)

    code, resp = flush_intents()
    pretty(f"DELETE /intents (flush) -> status {code}", resp)

    print("\n>>> AGORA faça no Mininet (NÃO aqui):")
    print(" - ping entre hosts no mesmo switch")
    print(" - ping atravessando o switch do meio")
    print("Depois volte aqui e aperte ENTER para coletar intents/flows...")
    input()

    print_snapshot("CENÁRIO 1 (após pings)")

    # =========================
    # CENÁRIO 2: com Reactive Forwarding
    # =========================
    pretty("CENÁRIO 2: Ativando Reactive Forwarding (org.onosproject.fwd)", {})
    code, resp = set_app_active("org.onosproject.fwd", active=True)
    pretty(f"POST /applications/org.onosproject.fwd/active -> status {code}", resp)

    print("\n>>> AGORA faça no Mininet (NÃO aqui):")
    print(" - ping entre hosts no mesmo switch")
    print(" - ping atravessando o switch do meio")
    print("Depois volte aqui e aperte ENTER para coletar intents/flows...")
    input()

    print_snapshot("CENÁRIO 2 (após pings)")

    # =========================
    # CENÁRIO 3: intents manuais sem Reactive Forwarding
    # =========================
    pretty("CENÁRIO 3: Desativando Reactive Forwarding + flush intents", {})
    code, resp = set_app_active("org.onosproject.fwd", active=False)
    pretty(f"POST /applications/org.onosproject.fwd/deactive -> status {code}", resp)

    code, resp = flush_intents()
    pretty(f"DELETE /intents (flush) -> status {code}", resp)

    print("\n>>> (Opcional) Se você deixar um ping rodando, ele deve parar após flush.")
    print("Quando estiver pronta para criar HOST-TO-HOST intent, aperte ENTER.")
    input()

    # Host-to-Host intent (payload pode variar por versão)
    # Tente preencher com os MACs reais (pegar no ONOS /hosts ou no Mininet 'arp -n' / 'dump')
    host_to_host_payload = {
        "type": "HostToHostIntent",
        "appId": "org.onosproject.cli",
        "one": "76:1C:13:71:15:38/None",
        "two": "6E:43:9B:C7:BF:C2/None"
    }
    pretty("Criando HostToHostIntent (AJUSTE MACs se necessário)", host_to_host_payload)
    code, resp = create_intent(host_to_host_payload)
    pretty(f"POST /intents (HostToHostIntent) -> status {code}", resp)

    print("\n>>> AGORA faça no Mininet:")
    print(" - ping que deve voltar a funcionar (ex.: h1 ping -c 1 h4)")
    print("Depois volte aqui e aperte ENTER.")
    input()

    print_snapshot("CENÁRIO 3A (HostToHostIntent)")

    print("\n>>> Agora vou dar flush de intents antes do Point-to-Point. Aperte ENTER.")
    input()
    code, resp = flush_intents()
    pretty(f"DELETE /intents (flush) -> status {code}", resp)

    # Point-to-Point intent (payload pode variar por versão)
    point_to_point_payload = {
        "type": "PointToPointIntent",
        "appId": "org.onosproject.cli",
        "ingressPoint": "of:0000000000000001/1",
        "egressPoint": "of:0000000000000004/1"
    }
    pretty("Criando PointToPointIntent (AJUSTE device/port se necessário)", point_to_point_payload)
    code, resp = create_intent(point_to_point_payload)
    pretty(f"POST /intents (PointToPointIntent) -> status {code}", resp)

    print("\n>>> AGORA faça no Mininet:")
    print(" - ping que deve voltar a funcionar (ex.: h1 ping -c 1 h4)")
    print("Depois volte aqui e aperte ENTER.")
    input()

    print_snapshot("CENÁRIO 3B (PointToPointIntent)")

    print("\nFIM: salve a saída do terminal como evidência (copiar/colar em um .txt).")


if __name__ == "__main__":
    main()
