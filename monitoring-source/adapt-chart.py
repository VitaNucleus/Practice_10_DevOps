from pathlib import Path

import yaml


templates = Path("promgra/templates")
names = {"prometheus", "grafana", "blackbox"}
expected = {
    (kind, name)
    for kind in ("Deployment", "Service")
    for name in names
}
resources = {}

for path in sorted(templates.glob("*.y*ml")):
    if path.name == "monitoring-config.yaml":
        continue

    obj = yaml.safe_load(path.read_text(encoding="utf-8"))
    key = (obj["kind"], obj["metadata"]["name"])

    if key not in expected or key in resources:
        raise SystemExit(f"Unexpected or duplicate resource: {path}: {key}")

    resources[key] = (path, obj)

if set(resources) != expected:
    missing = sorted(expected - set(resources))
    raise SystemExit(f"Missing generated resources: {missing}")

mount_paths = {
    "prometheus": ("prometheus.yml", "/etc/prometheus/prometheus.yml"),
    "blackbox": ("blackbox.yml", "/etc/blackbox/blackbox.yml"),
    "grafana": (
        "grafana-datasource.yml",
        "/etc/grafana/provisioning/datasources/lab10.yml",
    ),
}

for (kind, name), (path, obj) in resources.items():
    obj.pop("status", None)

    if kind == "Deployment":
        pod = obj["spec"]["template"]["spec"]
        container = pod["containers"][0]
        key, mount_path = mount_paths[name]

        volume = {
            "name": "monitoring-config",
            "configMap": {"name": "__MONITORING_CONFIG__"},
        }
        mount = {
            "name": "monitoring-config",
            "mountPath": mount_path,
            "subPath": key,
            "readOnly": True,
        }
        pod.setdefault("volumes", []).append(volume)
        container.setdefault("volumeMounts", []).append(mount)

        if name == "prometheus":
            container["args"] = [
                "--config.file=/etc/prometheus/prometheus.yml",
                "--storage.tsdb.path=/prometheus",
            ]
        elif name == "blackbox":
            container["args"] = ["--config.file=/etc/blackbox/blackbox.yml"]
        elif name == "grafana":
            secret_ref = {
                "name": "__GRAFANA_SECRET__",
                "key": "admin-password",
            }
            admin_user = {"name": "GF_SECURITY_ADMIN_USER", "value": "admin"}
            admin_password = {
                "name": "GF_SECURITY_ADMIN_PASSWORD",
                "valueFrom": {"secretKeyRef": secret_ref},
            }
            container["env"] = [admin_user, admin_password]

    elif kind == "Service" and name == "grafana":
        obj["spec"]["type"] = "LoadBalancer"
        obj["spec"]["ports"][0]["port"] = "__GRAFANA_PORT__"
        obj["spec"]["ports"][0]["targetPort"] = 3000

    text = yaml.safe_dump(obj, sort_keys=False)
    text = text.replace("__MONITORING_CONFIG__", "{{ .Release.Name }}-config")
    text = text.replace(
        "__GRAFANA_SECRET__", "{{ .Values.grafana.existingSecret | quote }}"
    )
    text = text.replace("__GRAFANA_PORT__", "{{ .Values.grafana.service.port }}")
    path.write_text(text, encoding="utf-8")

print(f"Adapted {len(resources)} Kompose resources.")
