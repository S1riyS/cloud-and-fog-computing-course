# Лабораторная работа 4. Проба как причина аварии

ИСУ `413732`

Вариант B: «Вечный CrashLoopBackOff» (медленный старт без `startupProbe`).

## Подготовка стенда

```text
❯ kubectl config current-context
k3d-p5
❯ k3d cluster create lab4
INFO[0000] Prep: Network                                
INFO[0000] Created network 'k3d-lab4'                   
INFO[0000] Created image volume k3d-lab4-images         
INFO[0000] Starting new tools node...                   
INFO[0000] Starting node 'k3d-lab4-tools'               
INFO[0001] Creating node 'k3d-lab4-server-0'            
INFO[0001] Creating LoadBalancer 'k3d-lab4-serverlb'    
INFO[0001] Using the k3d-tools node to gather environment information 
INFO[0001] Starting new tools node...                   
INFO[0001] Starting node 'k3d-lab4-tools'               
INFO[0002] Starting cluster 'lab4'                      
INFO[0002] Starting servers...                          
INFO[0002] Starting node 'k3d-lab4-server-0'            
INFO[0008] All agents already running.                  
INFO[0008] Starting helpers...                          
INFO[0008] Starting node 'k3d-lab4-serverlb'            
INFO[0015] Injecting records for hostAliases (incl. host.k3d.internal) and for 3 network members into CoreDNS configmap...
INFO[0017] Cluster 'lab4' created successfully!         
INFO[0017] You can now use it like this:                
kubectl cluster-info
❯ kubectl config use-context k3d-lab4
Switched to context "k3d-lab4".
❯ kubectl config current-context
k3d-lab4
```

## 1. Теоретический расчет (MTTD)

Исходный манифест: только `livenessProbe` `exec` `test -f /tmp/healthy`. `readinessProbe`, `startupProbe` и Service нет. `/tmp/healthy` появляется после `sleep 35`.

| Параметр | Значение |
| --- | --- |
| `initialDelaySeconds` | 10 |
| `periodSeconds` | 5 |
| `failureThreshold` | 3 |
| `timeoutSeconds` | 1 (по умолчанию) |
| `successThreshold` | 1 (по умолчанию) |

Пока пробы уже идут, MTTD считается от момента сбоя.

```text
MTTD_min = timeoutSeconds + (failureThreshold - 1) * periodSeconds
         = 1 + (3 - 1) * 5 = 11 с

MTTD_max = failureThreshold * periodSeconds + timeoutSeconds
         = 3 * 5 + 1 = 16 с
```

В этом варианте файла нет с нулевой секунды, liveness молчит `initialDelaySeconds`. Первая проверка в момент 10 с, дальше каждые 5 с. `test -f` падает сразу, полный `timeoutSeconds` не выжидается. Решение убить контейнер — на третьей неудаче:

```text
T_kill = initialDelaySeconds + (failureThreshold - 1) * periodSeconds
       = 10 + (3 - 1) * 5 = 20 с
```

25 с из текста варианта — это `10 + 3 * 5`: на один интервал больше, потому что первая проба идёт сразу после задержки, а не ещё через период.

- Service Endpoints. Service нет, `readinessProbe` нет: под с трафика отдельно не снимается. Пока контейнер жив, kubelet считает его Ready, хотя `/tmp/healthy` ещё нет.
- Liveness. Решение о перезапуске — около 20 с от старта контейнера, раньше чем закончится `sleep 35`.

## 2. Воспроизведение аварии

Наблюдение около 3,5 минут. Сырые `kubectl get events` и `kubectl describe pods` — в `incident_evidence.log`.

```text
❯ kubectl config current-context
k3d-lab4
❯ kubectl apply -f src/broken_manifest.yaml
deployment.apps/slow-app created
❯ kubectl get pods -w
NAME                        READY   STATUS              RESTARTS   AGE
slow-app-7fb745c68f-wbnnr   0/1     ContainerCreating   0          0s
slow-app-7fb745c68f-wbnnr   0/1     ContainerCreating   0          0s
slow-app-7fb745c68f-wbnnr   1/1     Running             0          7s
slow-app-7fb745c68f-wbnnr   1/1     Running             1 (0s ago)   60s
slow-app-7fb745c68f-wbnnr   1/1     Running             2 (0s ago)   110s
slow-app-7fb745c68f-wbnnr   1/1     Running             3 (0s ago)   2m40s
slow-app-7fb745c68f-wbnnr   1/1     Running             4 (0s ago)   3m30s
❯ kubectl get pods
NAME                        READY   STATUS    RESTARTS     AGE
slow-app-7fb745c68f-wbnnr   1/1     Running   4 (0s ago)   3m30s
❯ kubectl get events --sort-by='.lastTimestamp' > report/incident_evidence.log
❯ kubectl describe pods -l app=probe-demo >> report/incident_evidence.log
```

У предыдущего контейнера `Started` 21:37:09, `Killing` около 21:37:29, `Finished` 21:37:59, код 137. За окно: `Unhealthy` ×12 и `Killing` ×4, по 3 неудачи на одно убийство. В `kubectl get pods` под снова `Running`: съём попал между рестартами, строки `CrashLoopBackOff` нет. Образ первый раз скачивался 7 с, время аварии считалось от `Started`.

## 3. Диагностика механизма

Контейнер убивает kubelet. `startupProbe` нет, поэтому liveness работает уже на старте. С 10-й секунды каждые 5 с идёт `test -f /tmp/healthy`, файла нет: процесс ещё в `sleep 35`. Три неудачи дают `Unhealthy`, затем `Killing`.

Дальше `restartPolicy: Always`. kubelet шлёт PID 1 (`sh`) SIGTERM, init его не завершает. Через `terminationGracePeriodSeconds` по умолчанию (30 с) приходит SIGKILL: код 137 и ~50 с между `Started` и `Finished`, хотя решение принято на ~20-й секунде. К `touch /tmp/healthy` убийство уже запущено.

Новый контейнер получает те же пороги, цикл не кончается. Паузы `CrashLoopBackOff` нет: контейнер живёт ~50 с, дольше стартового backoff 10 с, следующий стартует сразу. `readinessProbe` нет, поэтому между рестартами под снова `Running` и `Ready`.

## 4. Исправление

В `src/fixed_manifest.yaml` добавлена `startupProbe`: тот же `test -f /tmp/healthy`, `periodSeconds: 5`, `failureThreshold: 10` (запас около 50 с, больше 35 с прогрева). Пока startup не успешна, liveness не запускается. У `livenessProbe` период 5 с и порог 3, `initialDelaySeconds: 0`.

```text
❯ kubectl delete -f src/broken_manifest.yaml
❯ kubectl apply -f src/fixed_manifest.yaml
deployment.apps/slow-app created
❯ kubectl get pods -w
NAME                        READY   STATUS              RESTARTS   AGE
slow-app-68d66765f5-48vsz   0/1     ContainerCreating   0          0s
slow-app-68d66765f5-48vsz   0/1     ContainerCreating   0          1s
slow-app-68d66765f5-48vsz   0/1     Running             0          1s
slow-app-68d66765f5-48vsz   0/1     Running             0          41s
slow-app-68d66765f5-48vsz   1/1     Running             0          41s
❯ kubectl get pods
NAME                        READY   STATUS    RESTARTS   AGE
slow-app-68d66765f5-48vsz   1/1     Running   0          3m18s
```

`kubectl delete` ничего не вывел (был удален ранее, без сохранения вывода для отчета).

`initialDelaySeconds: 60` тоже пропустил бы старт в 35 с, но это слепая пауза на каждом запуске: реальный сбой сразу после старта не виден все 60 с. `startupProbe` тратит длинный бюджет только на старт и после первой удачи отдаёт контроль обычной liveness.

## 5. Выводы

1. Почему `livenessProbe`, проверяющая внешнюю базу данных, превращает локальный сбой БД в полную деградацию всего кластера приложений?

Если база недоступна, liveness падает у всех реплик. kubelet убивает контейнеры, хотя приложение живо. Рестарт базу не чинит, поды крутятся в рестартах и при возврате базы снова все сразу к ней подключаются. Снимать трафик должна `readinessProbe`.

2. В чем принципиальное архитектурное преимущество `startupProbe` перед установкой большого значения `initialDelaySeconds` в `livenessProbe`?

Большой `initialDelaySeconds` — слепая пауза на каждом старте: пока она не кончилась, liveness не видит даже реальный сбой. `startupProbe` проверяет приложение, пока оно не поднялось, и только потом включает обычную liveness.

3. Почему проверка `tcpSocket` не способна обнаружить зависание (deadlock) рабочего процесса приложения?

`tcpSocket` смотрит только, принимает ли ядро TCP-соединение. Порт может быть открыт, даже если рабочие потоки зависли и запросы не обрабатываются.

4. К каким негативным последствиям в продакшене приводит установка слишком агрессивных параметров проб (`periodSeconds: 1`, `timeoutSeconds: 1`, `failureThreshold: 1`)?

Одна задержка больше секунды сразу даёт `Unhealthy`. Под уходит из трафика или контейнер перезапускается без повторной попытки. Получаются ложные рестарты, лишняя нагрузка от частых проб и лавина перезапусков.
