<p align="center">
  <img src="assets/foundations-brick.webp" width="148" alt="Foundations">
</p>

<h1 align="center">FOUNDATIONS · Monitoring</h1>

<p align="center">用于收集和查询 Kubernetes 指标、日志、追踪和性能剖析数据的 Grafana 技术栈。</p>

<p align="center">
  <a href="../README.md#what-runs-where"><img src="https://img.shields.io/badge/Observability-Grafana-f46800?style=flat-square" alt="Observability · Grafana"></a>
</p>

<p align="center">
  <a href="../README.md">English</a> &nbsp;·&nbsp; <a href="README.es.md">Español</a> &nbsp;·&nbsp; <a href="README.fr.md">Français</a> &nbsp;·&nbsp; <a href="README.pt-BR.md">Português (Brasil)</a> &nbsp;·&nbsp; <strong>简体中文</strong>
</p>

## 架构

Grafana 查询中心集群中的服务。Mimir 存储指标，Loki 接收日志，Tempo 接收追踪数据，Pyroscope 接收性能剖析数据。Alloy 在各远端集群收集遥测数据，并将其发往所在区域的中心存储服务。

## 快速开始

在仓库根目录渲染英国区域的中心集群配置。

~~~sh
MODE=central REGION=uk helmfile template --skip-deps
~~~

使用 `MODE=spoke` 在远端集群部署采集器，或使用 `REGION=us` 选择美国区域配置。运行 `helmfile apply` 前，请确认 Kubernetes 上下文，检查 [Chart 的 values 文件](../deploy/chart/values.yaml)，并设置 `global.clusterName`、`global.accountName` 和 `global.environment`。

[Argo CD](../README.md#argo-cd) 直接使用 Helm Chart。请在 Application 中设置部署模式和区域参数。检查[中心服务地址](../README.md#central-endpoints)，并确认发送数据的 VPC 已关联私有 DNS 区域。

[完整英文文档](../README.md)

## 参与贡献

欢迎贡献。请说明改动内容以及你是如何验证的。 [提交拉取请求](https://github.com/BradleyDavel/foundations-monitoring/pulls).
