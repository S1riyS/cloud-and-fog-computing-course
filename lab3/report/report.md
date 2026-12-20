# Лабораторная работа №3. Docker Internals + Docker Swarm

Выполнил: Анкудинов Кирилл Константинович  
ИСУ: `413732`

## Часть A. Docker Internals

### Стенд

Работа выполнялась на macOS. Namespaces, cgroup, overlay и iptables снимались в Linux VM Docker Desktop.

```text
❯ docker version
Client:
 Version:           29.7.2
 OS/Arch:           darwin/arm64
 Context:           desktop-linux
Server: Docker Desktop 4.88.1 (237512)
 Engine:
  Version:          29.7.2
  OS/Arch:          linux/arm64
❯ docker info
 Storage Driver: overlayfs
  driver-type: io.containerd.snapshotter.v1
 Cgroup Driver: cgroupfs
 Cgroup Version: 2
 Kernel Version: 7.0.12-linuxkit
 Operating System: Docker Desktop
 Architecture: aarch64
 Docker Root Dir: /var/lib/docker
 Firewall Backend: iptables
❯ iptables -V
iptables v1.8.9 (nf_tables)
```

Доступ к объектам ОС внутри VM:

```text
❯ docker run --rm --privileged --pid=host alpine:3.20 nsenter -t 1 -m -u -i -n -p -- <команда>
```

Контейнер части A:

```text
❯ docker run -d --name lab3-part-a --hostname lab3-part-a --memory=128m --cpus=0.5 --pids-limit=64 -p 18080:8080 lab-ubuntu:latest perl -MIO::Socket::INET -e '...'
b9183e7c368d1b0d7aa93b47592316ac33c09715d5e11a62cccf1731f0ef940d
❯ docker inspect lab3-part-a --format 'Id={{.Id}} Pid={{.State.Pid}} IP={{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}} Memory={{.HostConfig.Memory}} NanoCpus={{.HostConfig.NanoCpus}}'
Id=b9183e7c368d1b0d7aa93b47592316ac33c09715d5e11a62cccf1731f0ef940d Pid=60572 IP=172.17.0.3 Memory=134217728 NanoCpus=500000000
❯ curl -sS http://127.0.0.1:18080/
lab3-part-a-ok
```

### A1. Namespaces, cgroup, overlay

Namespaces VM PID 1:

```text
❯ ls -l /proc/1/ns
cgroup -> cgroup:[4026531835]
ipc -> ipc:[4026531839]
mnt -> mnt:[4026531832]
net -> net:[4026531833]
pid -> pid:[4026531836]
time -> time:[4026531834]
user -> user:[4026531837]
uts -> uts:[4026531838]
```

Namespaces процесса контейнера, PID `60572`:

```text
❯ ls -l /proc/60572/ns
cgroup -> cgroup:[4026535979]
ipc -> ipc:[4026535977]
mnt -> mnt:[4026535975]
net -> net:[4026535980]
pid -> pid:[4026535978]
time -> time:[4026536109]
user -> user:[4026531837]
uts -> uts:[4026535976]
```

Отличаются `cgroup`, `ipc`, `mnt`, `net`, `pid`, `time`, `uts`. Общий только `user:[4026531837]`. Внутри контейнера PID 1 смотрит в тот же `pid:[4026535978]`, hostname `lab3-part-a`.

Cgroup:

```text
❯ cat /proc/60572/cgroup
0::/../b9183e7c368d1b0d7aa93b47592316ac33c09715d5e11a62cccf1731f0ef940d
❯ cat /sys/fs/cgroup/docker/b9183e7c368d1b0d7aa93b47592316ac33c09715d5e11a62cccf1731f0ef940d/memory.max
134217728
❯ cat /sys/fs/cgroup/docker/b9183e7c368d1b0d7aa93b47592316ac33c09715d5e11a62cccf1731f0ef940d/cpu.max
50000 100000
❯ cat /sys/fs/cgroup/docker/b9183e7c368d1b0d7aa93b47592316ac33c09715d5e11a62cccf1731f0ef940d/pids.max
64
❯ docker exec lab3-part-a cat /proc/1/cgroup
0::/
❯ docker exec lab3-part-a cat /sys/fs/cgroup/memory.max
134217728
❯ docker exec lab3-part-a cat /sys/fs/cgroup/cpu.max
50000 100000
❯ docker exec lab3-part-a cat /sys/fs/cgroup/pids.max
64
```

Путь на VM: `/sys/fs/cgroup/docker/b9183e7c368d1b0d7aa93b47592316ac33c09715d5e11a62cccf1731f0ef940d`. Внутри контейнера из-за cgroup namespace тот же набор виден как `/sys/fs/cgroup`.

Overlay. Каталога `/var/lib/docker/overlay2` нет: Docker Desktop использует containerd snapshotter `overlayfs`.

```text
❯ ls -ld /var/lib/docker/overlay2
ls: cannot access '/var/lib/docker/overlay2': No such file or directory
❯ findmnt -n /var/lib/docker/rootfs/overlayfs/b9183e7c368d1b0d7aa93b47592316ac33c09715d5e11a62cccf1731f0ef940d
/var/lib/docker/rootfs/overlayfs/b9183e7c368d1b0d7aa93b47592316ac33c09715d5e11a62cccf1731f0ef940d overlay overlay rw,relatime,lowerdir=/var/lib/desktop-containerd/daemon/io.containerd.snapshotter.v1.overlayfs/snapshots/821/fs:/var/lib/desktop-containerd/daemon/io.containerd.snapshotter.v1.overlayfs/snapshots/223/fs:/var/lib/desktop-containerd/daemon/io.containerd.snapshotter.v1.overlayfs/snapshots/222/fs:/var/lib/desktop-containerd/daemon/io.containerd.snapshotter.v1.overlayfs/snapshots/216/fs,upperdir=/var/lib/desktop-containerd/daemon/io.containerd.snapshotter.v1.overlayfs/snapshots/822/fs,workdir=/var/lib/desktop-containerd/daemon/io.containerd.snapshotter.v1.overlayfs/snapshots/822/work,nouserxattr
```

| Слой | Путь |
| --- | --- |
| merged | `/var/lib/docker/rootfs/overlayfs/b9183e7c368d1b0d7aa93b47592316ac33c09715d5e11a62cccf1731f0ef940d` |
| upper | `/var/lib/desktop-containerd/daemon/io.containerd.snapshotter.v1.overlayfs/snapshots/822/fs` |
| work | `/var/lib/desktop-containerd/daemon/io.containerd.snapshotter.v1.overlayfs/snapshots/822/work` |
| lower | `.../snapshots/821/fs`, `.../223/fs`, `.../222/fs`, `.../216/fs` |

Файл, созданный в контейнере, появился в merged и upper и отсутствует в lower:

```text
❯ docker exec lab3-part-a sh -c 'echo written-from-container > /tmp/lab3-overlay-probe.txt'
❯ cat /var/lib/docker/rootfs/overlayfs/b9183e7c368d1b0d7aa93b47592316ac33c09715d5e11a62cccf1731f0ef940d/tmp/lab3-overlay-probe.txt
written-from-container
❯ cat /var/lib/desktop-containerd/daemon/io.containerd.snapshotter.v1.overlayfs/snapshots/822/fs/tmp/lab3-overlay-probe.txt
written-from-container
❯ ls /var/lib/desktop-containerd/daemon/io.containerd.snapshotter.v1.overlayfs/snapshots/821/fs/tmp/lab3-overlay-probe.txt
ls: cannot access '.../snapshots/821/fs/tmp/lab3-overlay-probe.txt': No such file or directory
```

### A2. Смена лимитов на лету

Лимиты менялись прямой записью в cgroup-файлы работающего контейнера:

```text
❯ echo 67108864 > /sys/fs/cgroup/docker/b9183e7c368d1b0d7aa93b47592316ac33c09715d5e11a62cccf1731f0ef940d/memory.max
❯ echo '20000 100000' > /sys/fs/cgroup/docker/b9183e7c368d1b0d7aa93b47592316ac33c09715d5e11a62cccf1731f0ef940d/cpu.max
❯ cat /sys/fs/cgroup/docker/b9183e7c368d1b0d7aa93b47592316ac33c09715d5e11a62cccf1731f0ef940d/memory.max
67108864
❯ cat /sys/fs/cgroup/docker/b9183e7c368d1b0d7aa93b47592316ac33c09715d5e11a62cccf1731f0ef940d/cpu.max
20000 100000
❯ docker exec lab3-part-a cat /sys/fs/cgroup/memory.max
67108864
❯ docker exec lab3-part-a cat /sys/fs/cgroup/cpu.max
20000 100000
❯ docker inspect lab3-part-a --format 'Memory={{.HostConfig.Memory}} NanoCpus={{.HostConfig.NanoCpus}} Pid={{.State.Pid}} Status={{.State.Status}}'
Memory=134217728 NanoCpus=500000000 Pid=60572 Status=running
```

Снаружи и изнутри новые лимиты совпали. PID остался `60572`. `docker inspect` продолжал показывать исходные 128 MiB и 0.5 CPU.

CPU после снижения квоты до 0.2:

```text
❯ cat /sys/fs/cgroup/docker/b9183e7c368d1b0d7aa93b47592316ac33c09715d5e11a62cccf1731f0ef940d/cpu.stat
nr_periods 30
nr_throttled 17
throttled_usec 1043297
❯ docker exec lab3-part-a perl -e 'my $end = time + 2; my $i=0; while(time < $end){ $i++ } print "loops=$i\n"'
loops=8458699
❯ cat /sys/fs/cgroup/docker/b9183e7c368d1b0d7aa93b47592316ac33c09715d5e11a62cccf1731f0ef940d/cpu.stat
nr_periods 43
nr_throttled 29
throttled_usec 1960218
```

Память: первая попытка занять 80 MiB при `memory.max=64MiB` прошла, потому что `memory.swap.max` ещё был `134217728`. `memory.events.max` при этом уже был 704. После отключения swap тот же запрос завершился OOM дочернего процесса:

```text
❯ echo 0 > /sys/fs/cgroup/docker/b9183e7c368d1b0d7aa93b47592316ac33c09715d5e11a62cccf1731f0ef940d/memory.swap.max
❯ docker exec lab3-part-a cat /sys/fs/cgroup/memory.swap.max
0
❯ docker exec lab3-part-a perl -e 'my $x = "a" x (80*1024*1024); print length($x)'
❯ echo $?
137
❯ cat /sys/fs/cgroup/docker/b9183e7c368d1b0d7aa93b47592316ac33c09715d5e11a62cccf1731f0ef940d/memory.events
max 725
oom 1
oom_kill 1
❯ curl -sS http://127.0.0.1:18080/
lab3-part-a-ok
```

HTTP-сервер контейнера после OOM дочернего процесса продолжал отвечать.

### A3. Путь пакета: veth → bridge → iptables/nftables

```text
❯ docker exec lab3-part-a cat /sys/class/net/eth0/ifindex
11
❯ docker exec lab3-part-a cat /sys/class/net/eth0/iflink
56
❯ nsenter -t 60572 -n -- ip addr show eth0
11: eth0@if56: <BROADCAST,MULTICAST,UP,LOWER_UP>
    inet 172.17.0.3/16 brd 172.17.255.255 scope global eth0
❯ nsenter -t 60572 -n -- ip route
default via 172.17.0.1 dev eth0
172.17.0.0/16 dev eth0 proto kernel scope link src 172.17.0.3
❯ ip -o link show
56: vetha90e78c@if11: <BROADCAST,MULTICAST,UP,LOWER_UP> mtu 65535 qdisc noqueue master docker0 state UP
❯ ip addr show docker0
16: docker0: <BROADCAST,MULTICAST,UP,LOWER_UP>
    inet 172.17.0.1/16 brd 172.17.255.255 scope global docker0
```

Цепочка: `eth0` контейнера (`ifindex 11`) → `vetha90e78c` (`ifindex 56`) → `docker0` → NAT VM.

Правила демона для этого контейнера:

```text
❯ iptables-save | grep -E '172.17.0.3|18080|docker0|MASQUERADE|DNAT'
-A POSTROUTING -s 172.17.0.0/16 ! -o docker0 -j MASQUERADE
-A POSTROUTING -s 172.17.0.3/32 -d 172.17.0.3/32 -p tcp -m tcp --dport 8080 -j MASQUERADE
-A DOCKER -p tcp -m tcp --dport 18080 -j DNAT --to-destination 172.17.0.3:8080
-A DOCKER -d 172.17.0.3/32 ! -i docker0 -o docker0 -p tcp -m tcp --dport 8080 -j ACCEPT
-A DOCKER-FORWARD -i docker0 -j ACCEPT
❯ nft list ruleset | grep 18080
tcp dport 18080 counter packets 0 bytes 0 dnat to 172.17.0.3:8080
```

Исходящий запрос контейнера к `1.1.1.1:80`:

```text
❯ iptables -t nat -L POSTROUTING -n -v
2      164  9813 MASQUERADE  ...  !docker0  172.17.0.0/16
❯ docker exec lab3-part-a perl ... HTTP to 1.1.1.1:80
HTTP/1.1 301 Moved Permanently
❯ iptables -t nat -L POSTROUTING -n -v
2      165  9873 MASQUERADE  ...  !docker0  172.17.0.0/16
❯ grep 172.17.0.3 /proc/net/nf_conntrack
src=172.17.0.3 dst=1.1.1.1 sport=38392 dport=80 src=1.1.1.1 dst=192.168.65.3 sport=80 dport=38392
```

Входящий запрос с VM на опубликованный порт `18080`:

```text
❯ iptables -t nat -L DOCKER -n -v
6        0     0 DNAT  tcp dpt:18080 to:172.17.0.3:8080
❯ HTTP from VM to 127.0.0.1:18080
lab3-part-a-ok
❯ HTTP from VM to 192.168.65.3:18080
lab3-part-a-ok
❯ iptables -t nat -L DOCKER -n -v
6        2   120 DNAT  tcp dpt:18080 to:172.17.0.3:8080
❯ nft list ruleset | grep 18080
tcp dport 18080 counter packets 2 bytes 120 dnat to 172.17.0.3:8080
❯ grep 18080 /proc/net/nf_conntrack
src=127.0.0.1 dst=127.0.0.1 sport=63340 dport=18080 src=172.17.0.3 dst=172.17.0.1 sport=8080 dport=63340
```

С macOS порт слушает Docker Desktop, и запрос приходит в VM уже на адрес контейнера:

```text
❯ lsof -nP -iTCP:18080 -sTCP:LISTEN
com.docke 29917 k.ankudinov  TCP *:18080 (LISTEN)
❯ grep 172.17.0.3 /proc/net/nf_conntrack
src=192.168.65.1 dst=172.17.0.3 sport=54704 dport=8080 src=172.17.0.3 dst=192.168.65.1 sport=8080 dport=54704
```

### Вывод по части A

Контейнер на этом стенде — процесс VM с отдельными namespaces, своим cgroup и overlay-mount. Лимиты живут в файлах cgroup и меняются у уже запущенного контейнера. Сеть контейнера выходит наружу через veth, `docker0` и конкретные правила DNAT/MASQUERADE демона.

## Часть B. Кластер Swarm

### B1. Топология

Кластер собран из шести Docker-in-Docker нод на сети `lab3-swarm`. По варианту: 6 manager, 0 worker, storage driver `overlay2`. Swarm-команды выполнялись внутри manager `lab3-node1`.

```text
❯ docker network create --driver bridge lab3-swarm
❯ docker run -d --privileged --name lab3-node1 --hostname node1 --network lab3-swarm -e DOCKER_TLS_CERTDIR= docker:24-dind --storage-driver=overlay2
❯ docker exec lab3-node1 docker info --format 'Driver={{.Driver}}'
overlay2
```

Ноды `lab3-node2`…`lab3-node6` подняты той же командой. Адреса и storage driver:

```text
❯ docker inspect lab3-node1 --format '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}'
172.21.0.2
❯ docker exec lab3-node1 docker info --format '{{.Driver}}'
overlay2
❯ docker inspect lab3-node2 --format '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}'
172.21.0.3
❯ docker inspect lab3-node3 --format '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}'
172.21.0.4
❯ docker inspect lab3-node4 --format '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}'
172.21.0.5
❯ docker inspect lab3-node5 --format '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}'
172.21.0.6
❯ docker inspect lab3-node6 --format '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}'
172.21.0.7
```

На всех шести нодах storage driver `overlay2`.

```text
❯ docker exec lab3-node1 docker swarm init --advertise-addr 172.21.0.2
Swarm initialized: current node (4p8r0mrt5zc9iiwiqmvhbojve) is now a manager.
❯ docker exec lab3-node1 docker swarm join-token -q manager
❯ docker exec lab3-node2 docker swarm join --token <manager-token> 172.21.0.2:2377
This node joined a swarm as a manager.
```

Ноды `node3`…`node6` присоединены тем же manager-токеном, каждая ответила `This node joined a swarm as a manager.`

```text
❯ docker exec lab3-node1 docker node ls
ID                            HOSTNAME   STATUS    AVAILABILITY   MANAGER STATUS   ENGINE VERSION
4p8r0mrt5zc9iiwiqmvhbojve *   node1      Ready     Active         Leader           24.0.9
pz021nz16va0qb5heojlfb1p1     node2      Ready     Active         Reachable        24.0.9
0xc24kqpef53k04zs5pm9dwdr     node3      Ready     Active         Reachable        24.0.9
ukz4sed0sc56cch37lx7nlrmy     node4      Ready     Active         Reachable        24.0.9
ixeqexkru0pum0n4z98zs4uqv     node5      Ready     Active         Reachable        24.0.9
6g6bpxr3lhk28gff165ztokge     node6      Ready     Active         Reachable        24.0.9
```

Raft-статус менеджеров:

```text
❯ docker exec lab3-node1 docker node inspect <id> --format 'Hostname={{.Description.Hostname}} Role={{.Spec.Role}} Status={{.Status.State}} Addr={{.Status.Addr}} Manager={{.ManagerStatus.Addr}} Leader={{.ManagerStatus.Leader}} Reachability={{.ManagerStatus.Reachability}}'
Hostname=node1 Role=manager Status=ready Addr=172.21.0.2 Manager=172.21.0.2:2377 Leader=true Reachability=reachable
Hostname=node2 Role=manager Status=ready Addr=172.21.0.3 Manager=172.21.0.3:2377 Leader=false Reachability=reachable
Hostname=node3 Role=manager Status=ready Addr=172.21.0.4 Manager=172.21.0.4:2377 Leader=false Reachability=reachable
Hostname=node4 Role=manager Status=ready Addr=172.21.0.5 Manager=172.21.0.5:2377 Leader=false Reachability=reachable
Hostname=node5 Role=manager Status=ready Addr=172.21.0.6 Manager=172.21.0.6:2377 Leader=false Reachability=reachable
Hostname=node6 Role=manager Status=ready Addr=172.21.0.7 Manager=172.21.0.7:2377 Leader=false Reachability=reachable
```

| Нода | IP | Роль | Raft |
| --- | --- | --- | --- |
| node1 | 172.21.0.2 | manager | Leader |
| node2 | 172.21.0.3 | manager | Reachable |
| node3 | 172.21.0.4 | manager | Reachable |
| node4 | 172.21.0.5 | manager | Reachable |
| node5 | 172.21.0.6 | manager | Reachable |
| node6 | 172.21.0.7 | manager | Reachable |

Кворум Raft для 6 менеджеров — 4. Worker-нод в топологии нет.

### B2. Стек и ловушка

Образы `yourrepo/flask-counter:v1` и `yourrepo/payment-stub:v1` собраны локально и загружены на все ноды через `docker save` / `docker load`. Затем развёрнут исходный `src/stack.yml`.

```text
❯ docker exec lab3-node1 docker stack deploy -c /tmp/stack.yml shop
Creating network shop_backend
Creating service shop_redis
Creating service shop_frontend
Creating service shop_payment-processor
❯ docker exec lab3-node1 docker stack services shop
NAME                     REPLICAS   IMAGE                       PORTS
shop_frontend            3/3        yourrepo/flask-counter:v1   *:8080->5000/tcp
shop_payment-processor   2/2        yourrepo/payment-stub:v1
shop_redis               0/1        redis:7-alpine
❯ docker exec lab3-node1 docker stack ps shop
NAME                       NODE      DESIRED STATE   CURRENT STATE            ERROR
shop_frontend.1            node5     Running         Running 9 seconds ago
shop_frontend.2            node6     Running         Running 9 seconds ago
shop_frontend.3            node4     Running         Running 9 seconds ago
shop_payment-processor.1   node2     Running         Running 7 seconds ago
shop_payment-processor.2   node1     Running         Running 7 seconds ago
shop_redis.1                         Running         Pending 15 seconds ago   "no suitable node (scheduling constraints not satisfied on 6 nodes)"
```

Диагностика шла по `docker node ls`, ролям нод, `docker service inspect` и constraint в стеке.

```text
❯ docker exec lab3-node1 docker node ls
ID                            HOSTNAME   STATUS    AVAILABILITY   MANAGER STATUS   ENGINE VERSION
4p8r0mrt5zc9iiwiqmvhbojve *   node1      Ready     Active         Leader           24.0.9
pz021nz16va0qb5heojlfb1p1     node2      Ready     Active         Reachable        24.0.9
0xc24kqpef53k04zs5pm9dwdr     node3      Ready     Active         Reachable        24.0.9
ukz4sed0sc56cch37lx7nlrmy     node4      Ready     Active         Reachable        24.0.9
ixeqexkru0pum0n4z98zs4uqv     node5      Ready     Active         Reachable        24.0.9
6g6bpxr3lhk28gff165ztokge     node6      Ready     Active         Reachable        24.0.9
❯ docker exec lab3-node1 docker service inspect shop_redis --pretty
Placement:
 Constraints: [node.role == worker]
```

На момент отказа все шесть нод были `Ready`, Raft leader был `node1`, storage driver на нодах — `overlay2`, overlay-сеть `shop_backend` уже создана, `frontend` и `payment-processor` стояли. У `redis` в исходном стеке constraint `node.role == worker`. Планировщик не находит подходящую ноду, задача остаётся `Pending`. Причина — placement: в топологии нет worker.

Исправление: constraint `node.role == manager` в `src/stack.fixed.yml`.

```text
❯ docker exec lab3-node1 docker stack deploy -c /tmp/stack.fixed.yml shop
Updating service shop_redis (id: fkgzzlmra89wh44y40vftsk80)
❯ docker exec lab3-node1 docker stack services shop
shop_frontend            3/3        yourrepo/flask-counter:v1   *:8080->5000/tcp
shop_payment-processor   2/2        yourrepo/payment-stub:v1
shop_redis               1/1        redis:7-alpine
❯ docker exec lab3-node1 docker service inspect shop_redis --format '{{json .Spec.TaskTemplate.Placement.Constraints}}'
["node.role == manager"]
❯ docker exec lab3-node1 docker service ps shop_redis --no-trunc
shop_redis.1   node3     Running         Running 10 seconds ago
```

Размещение после исправления: frontend на `node5`/`node6`/`node4`, payment на `node2`/`node1`, redis на `node3`.

### B3. Service discovery

Контейнер `shop_frontend` живёт внутри DinD-ноды `lab3-node5`, поэтому DNS снимался вложенным `docker exec`.

```text
❯ docker exec lab3-node5 docker exec 27c0590ead3d cat /etc/resolv.conf
nameserver 127.0.0.11
options ndots:0
❯ docker exec lab3-node5 docker exec 27c0590ead3d nslookup redis
Server:  127.0.0.11
Address: 127.0.0.11:53
Name: redis
Address: 10.0.1.2
❯ docker exec lab3-node5 docker exec 27c0590ead3d getent hosts redis
10.0.1.2          redis  redis
❯ docker exec lab3-node5 docker exec 27c0590ead3d getent hosts frontend
10.0.1.4          frontend  frontend
❯ docker exec lab3-node5 docker exec 27c0590ead3d getent hosts payment-processor
10.0.1.11         payment-processor  payment-processor
❯ docker exec lab3-node5 docker exec 27c0590ead3d getent hosts tasks.redis
10.0.1.16         tasks.redis  tasks.redis
❯ docker exec lab3-node5 docker exec 27c0590ead3d ping -c 2 redis
PING redis (10.0.1.2): 56 data bytes
64 bytes from 10.0.1.2: seq=0 ttl=64 time=0.171 ms
64 bytes from 10.0.1.2: seq=1 ttl=64 time=0.096 ms
```

Имена сервисов резолвятся во встроенном DNS Swarm в VIP overlay-сети `shop_backend`.

### B4. Overlay, VXLAN, ingress, routing mesh

```text
❯ docker exec lab3-node1 docker network ls
NETWORK ID     NAME              DRIVER    SCOPE
t5fs9rfrsmkc   ingress           overlay   swarm
w40jeaidmose   shop_backend      overlay   swarm
586c834ef8c7   docker_gwbridge   bridge    local
❯ docker exec lab3-node1 docker network inspect shop_backend --format 'Name={{.Name}} Driver={{.Driver}} Subnet={{(index .IPAM.Config 0).Subnet}} VXLAN={{index .Options "com.docker.network.driver.overlay.vxlanid_list"}} Encrypted={{index .Options "encrypted"}}'
Name=shop_backend Driver=overlay Subnet=10.0.1.0/24 VXLAN=4097 Encrypted=
❯ docker exec lab3-node1 docker network inspect ingress --format 'Name={{.Name}} Driver={{.Driver}} Ingress={{.Ingress}} Subnet={{(index .IPAM.Config 0).Subnet}} VXLAN={{index .Options "com.docker.network.driver.overlay.vxlanid_list"}}'
Name=ingress Driver=overlay Ingress=true Subnet=10.0.0.0/24 VXLAN=4096
❯ docker exec lab3-node1 docker network inspect shop_backend --format '{{range .Peers}}{{.IP}} {{end}}'
172.21.0.7 172.21.0.6 172.21.0.5 172.21.0.2 172.21.0.3 172.21.0.4
```

Peers обеих overlay-сетей — адреса всех шести нод. Overlay в стеке без шифрования. В default netns ноды интерфейса `vxlan0` нет; он лежит в overlay netns:

```text
❯ docker exec lab3-node1 ls /var/run/docker/netns
1-t5fs9rfrsm
1-w40jeaidmo
764c6bac4801
ingress_sbox
lb_w40jeaidm
❯ docker exec lab3-node1 nsenter --net=/var/run/docker/netns/1-w40jeaidmo ip addr show br0
11: br0: <BROADCAST,MULTICAST,UP,LOWER_UP> mtu 1450 qdisc noqueue state UP
    inet 10.0.1.1/24 brd 10.0.1.255 scope global br0
❯ docker exec lab3-node1 nsenter --net=/var/run/docker/netns/1-w40jeaidmo ip link show vxlan0
19: vxlan0@vxlan0: <BROADCAST,MULTICAST,UP,LOWER_UP> mtu 1450 qdisc noqueue master br0 state UNKNOWN
❯ docker exec lab3-node1 nsenter --net=/var/run/docker/netns/1-t5fs9rfrsm ip addr show br0
11: br0: <BROADCAST,MULTICAST,UP,LOWER_UP> mtu 1450 qdisc noqueue state UP
    inet 10.0.0.1/24 brd 10.0.0.255 scope global br0
❯ docker exec lab3-node1 netstat -ulnp
udp        0      0 0.0.0.0:4789            0.0.0.0:*
```

`shop_backend` идёт через VNI 4097, ingress — через VNI 4096, транспорт VXLAN — UDP/4789. В `ingress_sbox` адрес `10.0.0.2/24` и VIP `10.0.0.8/32`. В `lb_w40jeaidm` VIP сервисов: `10.0.1.2`, `10.0.1.4`, `10.0.1.11`.

Публикация порта и routing mesh:

```text
❯ docker exec lab3-node1 iptables -t nat -L DOCKER-INGRESS -n
DNAT       tcp dpt:8080 to:172.18.0.2:8080
❯ docker exec lab3-node1 docker service ps shop_frontend
shop_frontend.1   node5     Running
shop_frontend.2   node6     Running
shop_frontend.3   node4     Running
❯ docker exec lab3-node1 wget -q -O - http://127.0.0.1:8080/
frontend host=27c0590ead3d node= path=/
frontend host=9c8e8099efd7 node= path=/
frontend host=7f7635080a16 node= path=/
frontend host=27c0590ead3d node= path=/
```

На `node1` нет реплики frontend, запросы на `:8080` всё равно возвращают все три контейнера. Тот же набор ответов получен с `node2`…`node6`. Запрос, пришедший на любую ноду, попадает в `DOCKER-INGRESS`, затем в ingress sandbox `172.18.0.2` и балансируется на живую реплику.

### Вывод по части B

Swarm здесь — кластер из шести manager с одним Raft leader. Сервис живёт как желаемое число реплик плюс placement: неверный constraint оставляет задачу в `Pending` при полностью зелёном `docker node ls`. Межнодовая сеть — overlay поверх VXLAN, имена сервисов даёт DNS `127.0.0.11`, опубликованный порт обслуживает ingress routing mesh на каждой ноде.

## Часть C. Отказы и восстановление

Перед отказами кластер был полным: лидер `node1`, стек `3/3`, `2/2`, `1/1`. Redis стоял на `node3`.

```text
❯ docker exec lab3-node1 docker node ls
ID                            HOSTNAME   STATUS    AVAILABILITY   MANAGER STATUS   ENGINE VERSION
4p8r0mrt5zc9iiwiqmvhbojve *   node1      Ready     Active         Leader           24.0.9
pz021nz16va0qb5heojlfb1p1     node2      Ready     Active         Reachable        24.0.9
0xc24kqpef53k04zs5pm9dwdr     node3      Ready     Active         Reachable        24.0.9
ukz4sed0sc56cch37lx7nlrmy     node4      Ready     Active         Reachable        24.0.9
ixeqexkru0pum0n4z98zs4uqv     node5      Ready     Active         Reachable        24.0.9
6g6bpxr3lhk28gff165ztokge     node6      Ready     Active         Reachable        24.0.9
❯ docker exec lab3-node1 docker stack ps shop --no-trunc
shop_frontend.1            node5     Running
shop_frontend.2            node6     Running
shop_frontend.3            node4     Running
shop_payment-processor.1   node2     Running
shop_payment-processor.2   node1     Running
shop_redis.1               node3     Running
```

### C1. Отказ ноды с репликой

В топологии 0 worker, менеджеры сами исполняют задачи. Остановлен manager `node3`, на котором была единственная реплика Redis.

```text
❯ docker exec lab3-node1 docker node ps node3 --no-trunc
shop_redis.1   node3     Running         Running 8 minutes ago
❯ docker stop lab3-node3
lab3-node3
```

Через ~1.9 с `node3` ещё числился `Ready`, но Raft уже писал `Unreachable`. Через 11.185 с нода стала `Down`, и Swarm начал перенос Redis на `node4`.

```text
❯ docker exec lab3-node1 docker node ls
4p8r0mrt5zc9iiwiqmvhbojve *   node1      Ready     Active         Leader           24.0.9
pz021nz16va0qb5heojlfb1p1     node2      Ready     Active         Reachable        24.0.9
0xc24kqpef53k04zs5pm9dwdr     node3      Down      Active         Unreachable      24.0.9
ukz4sed0sc56cch37lx7nlrmy     node4      Ready     Active         Reachable        24.0.9
ixeqexkru0pum0n4z98zs4uqv     node5      Ready     Active         Reachable        24.0.9
6g6bpxr3lhk28gff165ztokge     node6      Ready     Active         Reachable        24.0.9
❯ docker exec lab3-node1 docker service ps shop_redis --no-trunc
shop_redis.1       node4     Running         Preparing less than a second ago
 \_ shop_redis.1   node3     Shutdown        Running 8 minutes ago
```

Новая реплика Redis перешла в `Running` на `node4` через 16.464 с после остановки `node3`. Лидер остался `node1`: из шести менеджеров выбыл один, кворум 4 сохранился.

```text
❯ docker exec lab3-node5 docker exec 27c0590ead3d ping -c 2 redis
PING redis (10.0.1.2): 56 data bytes
64 bytes from 10.0.1.2: seq=0 ttl=64 time=0.098 ms
64 bytes from 10.0.1.2: seq=1 ttl=64 time=0.078 ms
```

После эксперимента `lab3-node3` запущен снова и через 16.644 с вернулся в `Ready/Reachable`. Redis остался на `node4`.

### C2. Отказ лидера и переизбрание

Остановлен текущий Raft leader `node1`. Наблюдение шло с `lab3-node2`.

```text
❯ docker exec lab3-node1 docker node inspect self --format 'Hostname={{.Description.Hostname}} Leader={{.ManagerStatus.Leader}} Addr={{.ManagerStatus.Addr}}'
Hostname=node1 Leader=true Addr=172.21.0.2:2377
❯ docker stop lab3-node1
lab3-node1
❯ docker exec lab3-node2 docker node ls
Error response from daemon: rpc error: code = DeadlineExceeded desc = context deadline exceeded
```

Пока шли выборы, manager API на `node2` не отвечал. В логах `node3` выборы начались через ~9.9 с после остановки лидера:

```text
❯ docker logs lab3-node3
time="2026-12-20T14:26:22.893647555Z" level=info msg="3654fcb644e3d12f is starting a new election at term 2" module=raft node.id=0xc24kqpef53k04zs5pm9dwdr
time="2026-12-20T14:26:22.893673388Z" level=info msg="3654fcb644e3d12f became candidate at term 3" module=raft node.id=0xc24kqpef53k04zs5pm9dwdr
time="2026-12-20T14:26:22.897540013Z" level=info msg="3654fcb644e3d12f has received 4 MsgVoteResp votes and 0 vote rejections" module=raft node.id=0xc24kqpef53k04zs5pm9dwdr
time="2026-12-20T14:26:22.897546846Z" level=info msg="3654fcb644e3d12f became leader at term 3" module=raft node.id=0xc24kqpef53k04zs5pm9dwdr
time="2026-12-20T14:26:22.897554846Z" level=info msg="raft.node: 3654fcb644e3d12f elected leader 3654fcb644e3d12f at term 3" module=raft node.id=0xc24kqpef53k04zs5pm9dwdr
```

`node1` остановлен в `14:26:13Z`, `node3` стал лидером в `14:26:22.897Z`. Для шести менеджеров кворум равен 4; `node3` набрал 4 голоса.

```text
❯ docker exec lab3-node2 docker node ls
ID                            HOSTNAME   STATUS    AVAILABILITY   MANAGER STATUS   ENGINE VERSION
4p8r0mrt5zc9iiwiqmvhbojve     node1      Unknown   Active         Unreachable      24.0.9
pz021nz16va0qb5heojlfb1p1 *   node2      Ready     Active         Reachable        24.0.9
0xc24kqpef53k04zs5pm9dwdr     node3      Ready     Active         Leader           24.0.9
ukz4sed0sc56cch37lx7nlrmy     node4      Ready     Active         Reachable        24.0.9
ixeqexkru0pum0n4z98zs4uqv     node5      Ready     Active         Reachable        24.0.9
6g6bpxr3lhk28gff165ztokge     node6      Ready     Active         Reachable        24.0.9
❯ docker exec lab3-node3 docker node inspect node1 --pretty
Hostname:               node1
Status:
 State:   Unknown
 Message:               Node moved to "unknown" state due to leadership change in cluster
Manager Status:
 Raft Status:  Unreachable
 Leader:  No
❯ docker exec lab3-node2 docker stack services shop
shop_frontend            3/3
shop_payment-processor   2/2
shop_redis               1/1
❯ docker exec lab3-node2 wget -q -O - http://127.0.0.1:8080/
frontend host=9c8e8099efd7 node= path=/
frontend host=7f7635080a16 node= path=/
frontend host=27c0590ead3d node= path=/
```

Живых менеджеров осталось 5, кворум сохранился, сервисы продолжали отвечать. После возврата `node1` через 16.546 с нода снова стала `Ready/Reachable`, лидером остался `node3`. Реплика `payment-processor.2` с убитого `node1` переехала на `node3`.

### C3. Rolling update сломанного образа

У `shop_frontend` стратегия из стека: `parallelism=1`, `order=start-first`, `failure_action=pause`. Образ `yourrepo/flask-counter:v2` сразу завершается с кодом 1.

```text
❯ cat Dockerfile
FROM python:3.11-alpine
CMD ["python", "-c", "import sys; sys.stderr.write('flask-counter v2 intentionally broken\\n'); sys.exit(1)"]
❯ docker exec lab3-node3 docker service inspect shop_frontend --pretty
UpdateConfig:
 Parallelism: 1
 On failure: pause
 Update order:      start-first
ContainerSpec:
 Image:  yourrepo/flask-counter:v1
❯ docker exec lab3-node3 docker service update --image yourrepo/flask-counter:v2 shop_frontend
overall progress: 1 out of 3 tasks
service update paused: update paused due to failure or early termination of task qkhbm6ne2s7j9patowjkaiak9
```

Обновление встало на паузу через 11.463 с. Первая новая задача `v2` упала с `task: non-zero exit (1)`. Из-за `start-first` старая реплика на `node5` уже была снята.

```text
❯ docker exec lab3-node3 docker service inspect shop_frontend --format 'Image={{.Spec.TaskTemplate.ContainerSpec.Image}} Previous={{.PreviousSpec.TaskTemplate.ContainerSpec.Image}} Update={{json .UpdateStatus}}'
Image=yourrepo/flask-counter:v2 Previous=yourrepo/flask-counter:v1 Update={"State":"paused","StartedAt":"2026-12-20T14:27:40.066370257Z","Message":"update paused due to failure or early termination of task qkhbm6ne2s7j9patowjkaiak9"}
❯ docker exec lab3-node3 docker service ps shop_frontend --no-trunc
shop_frontend.1       yourrepo/flask-counter:v2   node1     Ready           Preparing
 \_ shop_frontend.1   yourrepo/flask-counter:v2   node1     Shutdown        Failed     "task: non-zero exit (1)"
 \_ shop_frontend.1   yourrepo/flask-counter:v1   node5     Shutdown
shop_frontend.2       yourrepo/flask-counter:v2   node5     Running         Preparing
 \_ shop_frontend.2   yourrepo/flask-counter:v1   node6     Running
shop_frontend.3       yourrepo/flask-counter:v1   node4     Running
```

Через 15 с спецификация сервиса оставалась на `v2`, `UpdateStatus.State=paused`, предыдущий образ — `v1`. Стратегия `failure_action: pause` остановила раскатку на месте. Авто-rollback включается при `failure_action: rollback`. Пока пауза держалась, Swarm продолжал перезапускать уже начатые слоты `v2`, и число живых реплик frontend упало до `1/3`.

Сервис возвращён вручную:

```text
❯ docker exec lab3-node3 docker service update --image yourrepo/flask-counter:v1 shop_frontend
❯ docker exec lab3-node3 docker stack services shop
shop_frontend            3/3        yourrepo/flask-counter:v1   *:8080->5000/tcp
shop_payment-processor   2/2        yourrepo/payment-stub:v1
shop_redis               1/1        redis:7-alpine
❯ docker exec lab3-node3 docker node ls
ID                            HOSTNAME   STATUS    AVAILABILITY   MANAGER STATUS   ENGINE VERSION
4p8r0mrt5zc9iiwiqmvhbojve     node1      Ready     Active         Reachable        24.0.9
pz021nz16va0qb5heojlfb1p1     node2      Ready     Active         Reachable        24.0.9
0xc24kqpef53k04zs5pm9dwdr *   node3      Ready     Active         Leader           24.0.9
ukz4sed0sc56cch37lx7nlrmy     node4      Ready     Active         Reachable        24.0.9
ixeqexkru0pum0n4z98zs4uqv     node5      Ready     Active         Reachable        24.0.9
6g6bpxr3lhk28gff165ztokge     node6      Ready     Active         Reachable        24.0.9
```

### Вывод по части C

Остановка manager с репликой Redis заняла ~11 с до `Down` и ~16 с до новой `Running`-задачи на другой ноде. Остановка лидера привела к выборам Raft и новому leader `node3` при сохранённом кворуме. Rolling update сломанного `v2` остановился на `pause`, спецификация осталась на `v2`.

## Итоговый вывод

`docker run` поднимает один контейнер на одном демоне. Swarm добавляет желаемое состояние сервиса, Raft между менеджерами, overlay на несколько нод и rolling update.

Контейнер по-прежнему сводится к namespaces, cgroup и overlay. Constraint `node.role == worker` при шести manager оставил Redis в `Pending` при всех нодах `Ready`.

После `docker stop lab3-node3` оркестратор сам создал новую задачу Redis на `node4`. После `docker stop lab3-node1` менеджеры провели Raft election, и кластер продолжил обслуживать `:8080`.

Имена `redis`/`frontend` резолвятся через `127.0.0.11` в VIP overlay, трафик между нодами идёт VXLAN, опубликованный порт принимает ingress на любой ноде. Rolling update меняет реплики по `update_config`: сломанный `v2` остановил раскатку на `pause`, спецификация осталась на `v2`.
