<p align="center">
  <img src="docs/assets/foundations-brick.webp" width="148" alt="Foundations">
</p>

<h1 align="center">FOUNDATIONS · Monitoring</h1>

<p align="center">A Grafana stack for collecting and querying Kubernetes metrics, logs, traces, and profiles.</p>

<p align="center">
  <a href="#what-runs-where"><img src="https://img.shields.io/badge/Observability-Grafana-f46800?style=flat-square" alt="Observability · Grafana"></a>
</p>

<p align="center">
  <strong>English</strong> &nbsp;·&nbsp; <a href="docs/README.es.md">Español</a> &nbsp;·&nbsp; <a href="docs/README.fr.md">Français</a> &nbsp;·&nbsp; <a href="docs/README.pt-BR.md">Português (Brasil)</a> &nbsp;·&nbsp; <a href="docs/README.zh-CN.md">简体中文</a>
</p>

<p align="center">
  <a href="#what-runs-where">Deploy the stack</a> &nbsp;·&nbsp; <a href="#graph">Architecture</a> &nbsp;·&nbsp; <a href="#contributing">Contributing</a>
</p>

This folder deploys the Foundations monitoring stack. The Grafana stack: Grafana, Mimir, Loki, Tempo, Pyroscope, Alloy, kube-state-metrics, and node-exporter.

## Overview

Think of the setup like this:

- Each spoke cluster has an Alloy agent.
- Alloy is the thing that looks around the cluster and collects telemetry.
- For metrics, Alloy uses Prometheus-style scraping. There is not a full Prometheus server running in each spoke.
- ServiceMonitors are disabled because Alloy is configured directly.
- The spoke Alloy agents send everything back to the central monitoring cluster.
- The central monitoring cluster stores the data and gives Grafana somewhere to query.
- Grafana is the UI. It does not scrape clusters itself.

In one sentence: Alloy collects in every cluster, central Mimir/Loki/Tempo/Pyroscope store the data, and Grafana reads from those central stores.

## Graph

The same graph is also available as [grafana-stack-flow.mmd](./grafana-stack-flow.mmd).

```mermaid
flowchart LR
  subgraph spoke["Spoke EKS clusters<br/>foundations dev/qa/uat/prod"]
    direction TB
    apps["Application pods<br/>/metrics on com.foundations.port"]
    ksm["kube-state-metrics<br/>Kubernetes object state"]
    node["node-exporter<br/>node metrics"]
    kubelet["Kubelet + cAdvisor<br/>pod/container resource metrics"]
    dns["ExternalDNS metrics"]
    eso["External Secrets metrics"]
    alloy_spoke["Alloy agent<br/>prometheus.scrape + loki + otel + pyroscope"]

    apps -->|"Prometheus scrape"| alloy_spoke
    ksm -->|"Prometheus scrape"| alloy_spoke
    node -->|"Prometheus scrape"| alloy_spoke
    kubelet -->|"Prometheus scrape"| alloy_spoke
    dns -->|"Prometheus scrape"| alloy_spoke
    eso -->|"Prometheus scrape"| alloy_spoke
  end

  subgraph central["Central monitoring cluster<br/>foundations-shared"]
    direction TB
    mimir["Mimir<br/>metrics storage + alert rules"]
    loki["Loki<br/>log storage"]
    tempo["Tempo<br/>trace storage + span metrics"]
    pyro["Pyroscope<br/>profile storage"]
    grafana["Grafana<br/>dashboards and explore"]
    s3["S3 bucket<br/>foundations-monitoring (UK)<br/>foundations-monitoring-use1 (US)"]
    slack["Slack<br/>alert notifications"]

    mimir --> s3
    loki --> s3
    tempo --> s3
    pyro --> s3

    mimir -->|"Prometheus datasource"| grafana
    loki -->|"Loki datasource"| grafana
    tempo -->|"Tempo datasource"| grafana
    pyro -->|"Pyroscope datasource"| grafana
    mimir -->|"Alertmanager route"| slack
  end

  alloy_spoke -->|"metrics: /api/v1/push<br/>regional private endpoint"| mimir
  alloy_spoke -->|"logs: /loki/api/v1/push<br/>regional private endpoint"| loki
  alloy_spoke -->|"traces: OTLP HTTP<br/>regional private endpoint"| tempo
  alloy_spoke -->|"profiles<br/>regional private endpoint"| pyro
```

## What Runs Where

Central monitoring cluster:

- Grafana runs here.
- Mimir runs here and stores metrics.
- Loki runs here and stores logs.
- Tempo runs here and stores traces.
- Pyroscope runs here and stores profiles.
- Alloy also runs here so the shared cluster can scrape itself.
- The central backends use `foundations-monitoring` in the UK and `foundations-monitoring-use1` in the US for durable S3 storage.

Grafana is available at <https://grafana.internal.foundations.cloud>. Sign-in uses
the shared Dex instance and GitHub: members of `Orginisation:development-team`
or `Orginisation:qa-team` receive Viewer access, while
`Orginisation:platform-team` members receive Admin access. Grafana's local login
remains available as a break-glass path.
Grafana's SQLite state is retained on a right-sized 1 GiB `gp2-csi` PVC. The
existing admin credential is projected from the
`foundations-monitoring` (UK) or `foundations-monitoring-use1` (US) AWS Secrets Manager object.

Spoke clusters:

- Alloy runs in each spoke.
- kube-state-metrics runs in each spoke.
- prometheus-node-exporter runs in each spoke.
- Spoke Alloy pushes data to the central internal hostnames.

[helmfile.yaml](./helmfile.yaml) deploys one release. It defaults to the UK region and central mode. It uses the current Kubernetes context and does not define cluster contexts.

Set `REGION=uk` or `REGION=us` to select a regional values file. Set `MODE=central` to deploy the monitoring backends, or `MODE=spoke` to deploy collectors. `MODE` and `REGION` are environment variables, not Helmfile label selectors.

Run these commands from the repository root:

```sh
# Defaults: UK region, central mode.
helmfile template --skip-deps
helmfile apply

# Select a region and mode explicitly.
MODE=central REGION=us helmfile apply
MODE=spoke REGION=uk helmfile apply
```

Use `template --skip-deps` in place of `apply` to render the selected configuration locally. `MODE` accepts `central` or `spoke`; an unsupported mode fails with a configuration error.

Helmfile loads the regional values file, then shared `values.yaml`. Matching shared values override regional settings. `MODE` sets `central.enabled` and `remote.enabled` after those files are merged. Set `global.clusterName`, `global.accountName`, and `global.environment` in your deployment values to identify the source of telemetry.

## Argo CD

Argo CD uses the Helm chart directly. It does not need to run Helmfile. The regional values file can be used in the Application's `spec.source`:

```yaml
source:
  repoURL: https://github.com/BradleyDavel/foundations-monitoring.git
  targetRevision: main
  path: deploy/chart
  helm:
    releaseName: central-monitoring
    valueFiles:
      - region/uk.yaml
    valuesObject:
      central:
        enabled: true
      remote:
        enabled: false
      global:
        clusterName: foundations-shared
        accountName: foundations-shared
        environment: shared
```

Set the Application destination namespace to `monitoring`. Keep `releaseName: central-monitoring`; the current service URLs use that release name and namespace.

Argo CD does not use the `MODE` or `REGION` environment variables. For a spoke, set `central.enabled: false` and `remote.enabled: true` in `helm.valuesObject`, along with the labels for that spoke cluster. Use `region/us.yaml` for US deployments. Paths in `valueFiles` are relative to the chart directory. See the [Argo CD Helm guide](https://argo-cd.readthedocs.io/en/stable/user-guide/helm/).

## Metrics Flow

Metrics are the Prometheus part of the stack.

1. Alloy discovers scrape targets inside the cluster.
2. Alloy scrapes those targets using Prometheus-style scrape components.
3. Alloy adds standard labels like `cluster`, `cluster_id`, `account`, `env`, and `region`.
4. Alloy remote-writes the metrics to central Mimir.
5. Grafana queries Mimir using its Prometheus datasource.

That means when Grafana says `Prometheus`, it is querying Mimir's Prometheus-compatible API. It is not talking to a spoke Prometheus server.

Also, the chart disables `ServiceMonitor` resources for these components. Scrape targets are controlled by the Alloy config in [deploy/chart/templates/alloy-configmap.yaml](./deploy/chart/templates/alloy-configmap.yaml).

## What Alloy Scrapes For Metrics

Alloy currently scrapes:

- kube-state-metrics on port `8080`.
- prometheus-node-exporter on port `9100`.
- Kubelet `/metrics/resource`.
- cAdvisor `/metrics/cadvisor`.
- Foundations application pods that have `com.foundations.category` matching `backend|ai` and expose `/metrics` on `com.foundations.port`.
- Alloy's own metrics on `127.0.0.1:12345`.
- ExternalDNS metrics on port `7979`.
- External Secrets pods on port `8080`.

So "everything is scraped" really means "everything this Alloy config knows how to discover and scrape." A new service needs the right labels and a working `/metrics` endpoint before it appears in Mimir/Grafana.

## Logs, Traces, And Profiles

The same Alloy agent also handles the non-metrics paths:

- Logs: Alloy tails Kubernetes pod logs and pushes them to central Loki.
- Traces: apps send OTLP traces to Alloy on ports `4317` or `4318`; Alloy forwards them to central Tempo.
- Profiles: apps send profiles to Alloy on port `4040`; Alloy forwards them to central Pyroscope when profiling is enabled.

Tempo can also generate span metrics and remote-write those metrics into Mimir, which is how trace-based service graphs and RED-style metrics become visible in Grafana.

## Central Endpoints

UK and US spokes send data to the same region-local internal hostnames:

- Metrics: `http://mimir.internal.foundations.cloud/api/v1/push`
- Logs: `http://loki.internal.foundations.cloud/loki/api/v1/push`
- Traces: `http://tempo.internal.foundations.cloud`
- Profiles: `http://pyroscope.internal.foundations.cloud`

Each region's private hosted zone must be associated with its shared-services,
pre-production application and production VPCs before the
spoke collectors are installed.

The central cluster itself uses in-cluster service DNS names instead, for example `central-monitoring-mimir-nginx.monitoring.svc.cluster.local`.

## Alerts

Alert rules are uploaded to Mimir's ruler by a Helm hook job. Mimir evaluates those rules against the metrics it has received from all clusters. Mimir Alertmanager then sends notifications to Slack using the configured webhook secret.

The important bit: alerts happen centrally because the metrics are centralized in Mimir.

## Files Worth Knowing

- [helmfile.yaml](./helmfile.yaml): deploys one release, with UK region and central mode as defaults.
- [deploy/chart/Chart.yaml](./deploy/chart/Chart.yaml): lists the stack dependencies.
- [deploy/chart/values.yaml](./deploy/chart/values.yaml): shared central and spoke configuration, including the common private telemetry endpoints.
- [deploy/chart/region/uk.yaml](./deploy/chart/region/uk.yaml) and [deploy/chart/region/us.yaml](./deploy/chart/region/us.yaml): regional AWS, storage, certificate, and secret settings.
- [deploy/chart/templates/alloy-configmap.yaml](./deploy/chart/templates/alloy-configmap.yaml): the main collector config.
- [deploy/chart/files/rules/kubernetes-workload-health.yaml](./deploy/chart/files/rules/kubernetes-workload-health.yaml): workload alert rules.
- [deploy/chart/files/dashboards](./deploy/chart/files/dashboards): Grafana dashboards loaded into the Foundations folder.

## Quick Troubleshooting

If a service is missing from Grafana metrics:

1. Check that the pod is running.
2. Check that it has `com.foundations.category` set to `backend`.
3. Check that it has `com.foundations.port`.
4. Check that `http://<pod-ip>:<port>/metrics` works from inside the cluster.
5. Check Alloy logs in that same cluster.
6. Check Mimir/Grafana using the `cluster` and `env` labels.

If logs are missing, start with Alloy in the spoke cluster and then Loki in central.

If traces are missing, check that the app sends OTLP to Alloy on `4317` or `4318`, then check Tempo in central.

## Contributing

Pull requests are welcome. Describe what changes and how you verified it. [Browse pull requests and start a new one](https://github.com/BradleyDavel/foundations-monitoring/pulls).
