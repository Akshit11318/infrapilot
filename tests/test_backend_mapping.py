"""Offline tests for Portainer JSON -> unified model mapping and log de-multiplexing."""

from __future__ import annotations

from infrapilot.backends.portainer_backend import (
    map_docker_container_detail,
    map_docker_container_summary,
    map_environment,
    map_k8s_pod_detail,
    map_k8s_pod_summary,
    parse_cpu_millicores,
    parse_duration,
    parse_mem_bytes,
)
from infrapilot.backends.portainer_client import demux_docker_logs


def test_demux_framed_logs() -> None:
    out = b"hello\n"
    err = b"boom\n"
    frame1 = bytes([1, 0, 0, 0]) + len(out).to_bytes(4, "big") + out
    frame2 = bytes([2, 0, 0, 0]) + len(err).to_bytes(4, "big") + err
    assert demux_docker_logs(frame1 + frame2) == "hello\nboom\n"


def test_demux_raw_logs_fallback() -> None:
    assert demux_docker_logs(b"plain unframed text\n") == "plain unframed text\n"


def test_parsers() -> None:
    assert parse_duration("15m") == 900
    assert parse_duration("2h") == 7200
    assert parse_mem_bytes("32Mi") == 32 * 1024 * 1024
    assert parse_mem_bytes("512M") == 512 * 1000 * 1000
    assert parse_cpu_millicores("10m") == 10
    assert parse_cpu_millicores("1") == 1000


def test_map_environment_kind() -> None:
    assert map_environment({"Id": 1, "Name": "local", "Type": 1, "Status": 1}).kind == "docker"
    assert map_environment({"Id": 2, "Name": "k3d", "Type": 5, "Status": 1}).kind == "kubernetes"


def test_docker_summary_parses_exit_code() -> None:
    w = map_docker_container_summary(
        1,
        {
            "Id": "abc123def456",
            "Names": ["/crashloop"],
            "Image": "ubuntu:22.04",
            "State": "exited",
            "Status": "Exited (137) 5 seconds ago",
            "Created": 1700000000,
        },
    )
    assert w.kind == "container"
    assert w.name == "crashloop"
    assert w.exit_code == 137
    assert w.ready is False


def test_docker_detail_redacts_env_and_flags_oom() -> None:
    info = {
        "Id": "abc123def456",
        "Name": "/memhog",
        "RestartCount": 14,
        "Created": "2026-06-07T00:00:00Z",
        "State": {
            "Status": "exited",
            "ExitCode": 137,
            "OOMKilled": True,
            "Health": {"Status": "unhealthy"},
        },
        "Config": {
            "Image": "node:18-alpine",
            "Env": ["SECRET=topsecret", "FOO=bar"],
            "Cmd": ["node", "-e", "..."],
        },
        "HostConfig": {"Memory": 67108864, "NanoCpus": 0},
        "Mounts": [{"Source": "/data", "Destination": "/app/data"}],
    }
    d = map_docker_container_detail(1, info)
    assert d.reason == "OOMKilled"
    assert d.restart_count == 14
    assert d.mem_limit_bytes == 67108864
    assert d.env_keys == ("SECRET", "FOO")
    # secret values must never appear
    assert "topsecret" not in repr(d)
    assert d.mounts == ("/data->/app/data",)


def test_k8s_summary_crashloop() -> None:
    pod = {
        "metadata": {
            "name": "crashloop-pod",
            "namespace": "infrapilot-lab",
            "creationTimestamp": "2026-06-07T00:00:00Z",
        },
        "spec": {"containers": [{"image": "busybox", "name": "c"}]},
        "status": {
            "phase": "Running",
            "containerStatuses": [
                {
                    "name": "c",
                    "ready": False,
                    "restartCount": 5,
                    "state": {"waiting": {"reason": "CrashLoopBackOff"}},
                },
            ],
        },
    }
    w = map_k8s_pod_summary(2, pod)
    assert w.kind == "pod"
    assert w.reason == "CrashLoopBackOff"
    assert w.restart_count == 5
    assert w.ready is False
    assert w.namespace == "infrapilot-lab"


def test_k8s_detail_parses_mem_limit() -> None:
    pod = {
        "metadata": {"name": "oom-pod", "namespace": "infrapilot-lab"},
        "spec": {
            "containers": [
                {
                    "image": "polinux/stress",
                    "name": "c",
                    "resources": {"limits": {"memory": "32Mi", "cpu": "100m"}},
                    "env": [{"name": "MODE", "value": "stress"}],
                    "volumeMounts": [{"mountPath": "/tmp"}],
                }
            ]
        },
        "status": {
            "phase": "Failed",
            "containerStatuses": [
                {
                    "name": "c",
                    "ready": False,
                    "restartCount": 3,
                    "state": {"terminated": {"reason": "OOMKilled", "exitCode": 137}},
                }
            ],
            "conditions": [{"type": "Ready", "status": "False"}],
        },
    }
    d = map_k8s_pod_detail(2, pod)
    assert d.reason == "OOMKilled"
    assert d.exit_code == 137
    assert d.mem_limit_bytes == 32 * 1024 * 1024
    assert d.cpu_limit == "100m"
    assert d.env_keys == ("MODE",)
    assert "Ready=False" in d.conditions
