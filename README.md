# Практическая работа №10. Kompose, Helm и Kustomize

## Цель работы

Преобразовать Compose-конфигурацию стека мониторинга в заготовку Helm-чарта с помощью Kompose. Развернуть стек в Kubernetes и изменить порт Grafana через Helm. Затем развернуть Flask и Redis в двух окружениях из общей базы Kustomize и проверить, что счётчики посещений независимы.

## 1. Среда выполнения

| Параметр | Значение |
|---|---|
| Управляющая VM | `devops-lab`, Ubuntu в VirtualBox |
| Пользователь | `runner` |
| Рабочий каталог | `~/devops_lab10` |
| Профиль и контекст Kubernetes | `lab10` |
| Драйвер Minikube | Docker |
| Namespace мониторинга | `lab10-monitoring` |
| Namespace приложения dev | `lab10-dev` |
| Namespace приложения prod | `lab10-prod` |
| Helm-релиз и чарт | `promgra`, `promgra-0.1.0` |

Для практики создан отдельный профиль Minikube. Готовность узла и наличие инструментов проверены до развёртывания.

![Версии инструментов и готовность узла Minikube](<screenshots/Инструменты и узел lab10.PNG>)

## 2. Конвертация Compose через Kompose

Для конвертации использована адаптированная копия Compose-конфигурации из практики №8 — [`monitoring-source/compose.yaml`](monitoring-source/compose.yaml). В ней оставлены сервисы Prometheus, Grafana и Blackbox Exporter.

Из каталога `monitoring-source` выполнена команда:

```bash
kompose -f compose.yaml convert --chart
```

Kompose создал заготовку в каталоге `compose/`: `Chart.yaml`, `README.md` и шесть манифестов — по одному Deployment и Service для каждого из трёх компонентов.

![Команда Kompose и список сгенерированных файлов](<screenshots/Kompose создал Helm chart.PNG>)

## 3. Доработка и установка Helm-чарта

Сгенерированная заготовка перенесена в каталог [`promgra/`](promgra/). Манифесты адаптированы скриптом [`monitoring-source/adapt-chart.py`](monitoring-source/adapt-chart.py).

- ConfigMap `promgra-config` содержит конфигурации Prometheus и Blackbox Exporter, а также настройку источника данных Grafana.
- Grafana получает пароль администратора из отдельного Kubernetes Secret `promgra-grafana-admin`. В `values.yaml` хранится только имя Secret.
- Service Grafana имеет тип `LoadBalancer`. Порт Service задаётся параметром `grafana.service.port`, а порт назначения в контейнере остаётся `3000`.
- Prometheus и Blackbox Exporter используют внутренние Service типа `ClusterIP`.

Перед установкой выполнены `helm lint`, рендеринг через `helm template` и серверная проверка манифестов. При первом серверном прогоне Kubernetes отклонил Deployment Grafana из-за пустого имени Secret. После исправления `values.yaml` манифест перегенерирован.

![Проверка Helm-чарта и значения параметров](<screenshots/Helm lint и values.PNG>)

Первая попытка установки оставила запись о релизе после отмены операции. Исправленный чарт применён через `helm upgrade`. На ревизии **2** релиз имел статус `deployed`, а Deployment Prometheus, Grafana и Blackbox Exporter показали `READY 1/1`.

Grafana была доступна из Ubuntu по адресу `http://10.108.136.102:3113/api/health`. Ответ содержал `"database": "ok"` и версию `13.4.0`.

![Релиз promgra, ресурсы Kubernetes и проверка Grafana на 3113](<screenshots/Релиз promgra и Grafana 3113.PNG>)

## 4. Обновление релиза: порт Grafana 3113 → 3456

В файле [`grafana-upgrade.yaml`](grafana-upgrade.yaml) задано переопределение порта:

```yaml
grafana:
  service:
    port: 3456
```

Обновление выполнено командой:

```bash
helm upgrade promgra ./promgra \
  --kube-context lab10 \
  --namespace lab10-moni \
  --wait --timeout 5m
```

| Параметр | До обновления | После обновления |
|---|---|---|
| Ревизия релиза | `2` | `3` |
| IP балансировщика Grafana | `10.108.136.102` | `10.108.136.102` |
| Порт Service | `3113` | `3456` |
| NodePort | `31014` | `31014` |
| Порт назначения в контейнере | `3000` | `3000` |
| Ответ `/api/health` | `"database": "ok"` | `"database": "ok"` |

В истории Helm ревизия `3` имеет статус `deployed`, предыдущая ревизия — `superseded`. Запрос к `/api/health` на новом порту подтвердил, что Grafana отвечает после обновления.

![История Helm, новый порт Service и проверка Grafana](<screenshots/Helm upgrade и Grafana 3456.PNG>)

## 5. Kustomize: общая база и окружения dev и prod

В каталоге [`kustomize/base/`](kustomize/base/) находятся общие манифесты Deployment и Service для Flask и Redis. Накладки [`dev`](kustomize/dev/) и [`prod`](kustomize/prod/) задают разные имена ресурсов, namespaces, параметры Flask и адреса Redis. В обоих окружениях используется один образ `flask:lab10`.

| Параметр | Dev | Prod |
|---|---|---|
| Namespace | `lab10-dev` | `lab10-prod` |
| Deployment Flask | `dev-flask-app` | `prod-flask-app` |
| Число реплик Flask в манифесте | `2` | `5` |
| Service Flask | `dev-service-devops` | `prod-service-devops` |
| Порт Service Flask | `54321` | `8000` |
| `ENV` | `DEVELOPMENT` | `PRODUCTION` |
| `REDIS_HOST` | `dev-redis` | `prod-redis` |
| Реплики Redis в манифесте | `1` | `1` |

Перед применением проверен результат рендеринга обеих накладок:

```bash
k10 kustomize kustomize/dev
k10 kustomize kustomize/prod
```

![Сравнение отрендеренных манифестов dev и prod](<screenshots/Рендеринг Kustomize dev и prod.PNG>)

После развёртывания проверены Deployment, Pod и Service в обоих пространствах имён:

```bash
k10 -n lab10-dev get deployments,pods,services -o wide
k10 -n lab10-prod get deployments,pods,services -o wide
```

![Ресурсы Kubernetes после развёртывания dev и prod](<screenshots/Ресурсы dev и prod.PNG>)

## 6. Проверка Flask и независимости счётчиков

Через Service типа `LoadBalancer` выполнены два запроса к dev и один к prod. Во всех ответах указана версия `lab10`.

| Запрос | Окружение в ответе | Значение `Visits` |
|---|---|---:|
| Первый запрос к dev | `DEVELOPMENT` | `1` |
| Второй запрос к dev | `DEVELOPMENT` | `2` |
| Первый запрос к prod | `PRODUCTION` | `1` |

Два запроса к dev обработали разные Pod, но счётчик продолжил расти. Проверка через `redis-cli GET hits` показала `2` в `dev-redis` и `1` в `prod-redis`. Это подтверждает, что реплики Flask внутри dev используют общий счётчик, а dev и prod хранят значения независимо.

![Ответы Flask и значения счётчиков в обоих Redis](<screenshots/Ответы Flask dev и prod и счётчики.PNG>)

## 7. Проверка мониторинга из Windows

Через SSH-туннель открыты:

| Интерфейс | Адрес в Windows |
|---|---|
| Prometheus | `http://127.0.0.1:19091/` |
| Grafana | `http://127.0.0.1:13456/` |

Доступ к Grafana подтверждён открытием главной страницы после входа. Результаты HTTP-проверок получены в интерфейсе **Prometheus**, запросом:

```promql
probe_success{job="blackbox-http"}
```

| Цель | `probe_success` на момент проверки |
|---|---:|
| `http://dev-service-devops.lab10-dev.svc.cluster.local:54321/healthz` | `1` |
| `https://etis.psu.ru` | `0` |
| `https://student.psu.ru` | `1` |

Проверка локального dev-сервиса и `student.psu.ru` прошла. Проверка `etis.psu.ru` на момент снимка не прошла; причина отдельно не устанавливалась. Запрос к `/healthz` проверяет доступ Flask к Redis и не увеличивает счётчик посещений.

![Результаты probe_success в Prometheus и главная страница Grafana](<screenshots/Prometheus и Grafana после развёртывания.PNG>)

## Итог

Kompose создал заготовку из шести манифестов, на основе которой подготовлен и развёрнут Helm-чарт мониторинга. После `helm upgrade` Grafana ответила на новом порту `3456`. Через Kustomize развёрнуты два окружения Flask и Redis: приложение вернуло разные значения `ENV`, а проверка Redis подтвердила независимые счётчики. Prometheus получил результаты HTTP-проверок, включая успешную проверку dev-сервиса внутри Kubernetes.

В репозиторий не включаются пароль Grafana, содержимое Kubernetes Secret и локальные файлы доступа к кластеру.
