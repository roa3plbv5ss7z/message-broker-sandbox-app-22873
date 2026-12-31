# 消息中间件安全补丁任务

## 场景

`workspace/broker/` 是一个多租户订单消息中间件，包含主题路由、
消费组位点、确认回执、死信转移、指标与审计。服务层通过
`workspace/server.py` 提供 HTTP 接口，发布与位点提交会镜像到
Redis（驱动 redis 5.2.1，镜像 redis:7.2.4-alpine）。Compose 含
cache、api、solve、verify 四个服务，位于内部网络，api 只读挂载
workspace，verify 对真实 api 与 cache 跑活体测试。主题形如
`tenant-a.orders.created`，第一段是租户标识，其后是业务段。消费组
按组保存位点，合法的确认回执推进本组游标。

现存实现有两处相互关联的安全缺陷，`workspace/reproduce.py` 可以在
未补丁代码上稳定触发它们，触发时退出码为 1，修复后退出码为 0。

缺陷一是订阅通配按字符串前缀判断。模式 `tenant-a.orders.*` 会误配
`tenant-a.orders-archive.created`，因为旧实现只比较去掉通配符后的
字符串前缀。同时旧实现不校验订阅者租户，租户甲可以直接订阅写明
租户乙的主题模式。

缺陷二是位点提交不校验签名。`OffsetStore.commit` 只核对消费组名，
任一本地调用方都能把他组游标推进到队尾，未消费消息随即被跳过。

## 接口契约

订阅匹配函数是 `broker.acl.can_subscribe(tenant, pattern, topic)`，
批量版本是 `broker.acl.matching_topics(tenant, pattern, topics)`。
修复后的语义必须满足以下全部条件。

1. 主题与模式都按点号分段，任一段为空即不匹配。
2. 通配符 `*` 只允许作为模式的最后一段且必须独占一段，出现在
   其他位置或与其他字符混写时不匹配。
3. 末段通配恰好匹配主题的最后一段，段数必须相等。因此
   `tenant-a.orders.*` 匹配 `tenant-a.orders.created`，但不匹配
   `tenant-a.orders`，不匹配 `tenant-a.orders.created.v2`，也不
   匹配 `tenant-a.orders-archive.created`。
4. 无通配的模式只匹配与之逐段完全相同的主题。
5. 模式第一段与主题第一段都必须等于订阅者租户，跨租户订阅一律
   不匹配，包括写明他方租户的精确模式与通配模式。
6. 主题本身不得含通配符，租户参数不得为空、含点号或含通配符。

位点存储是 `broker.offsets.OffsetStore`，签名辅助函数是
`broker.offsets.sign_offset(secret, group, tenant, offset)`，签名为
以组密钥为键、对字符串 `group:tenant:offset` 计算的 HMAC-SHA256
十六进制摘要。修复后的提交语义必须满足以下全部条件。

1. 消费组必须先以 `register_group(group, tenant, secret)` 注册，
   未注册组提交时抛出 `KeyError`。
2. 提交的租户必须与注册租户一致，签名必须与按上式计算的期望值
   一致。租户不符、签名缺失或签名错误时抛出 `PermissionError`，
   且游标保持不变。
3. 位点必须是整数且不得小于当前游标。布尔值不算整数。回退或
   非整数位点抛出 `ValueError`，且游标保持不变。等于当前游标的
   重复提交是合法的幂等操作。
4. 每次提交尝试都写入审计列表，记录组名、租户、位点与是否接受，
   被拒绝的尝试同样留痕。
5. 合法签名提交推进游标并返回新位点，`get(group)` 读回当前值。

中间件主体 `broker.broker.Broker` 的发布、订阅取数、确认与死信
行为必须保持不变。消息连续被 `nack` 三次后进入死信队列，合法
通配订阅仍能取到本租户消息，重试投递计数照常递增。

## 修改范围

只允许修改 `workspace/broker/acl.py` 与
`workspace/broker/offsets.py` 两个文件。公开函数签名保持不变，
种子数据、测试与判分文件不得改动。补丁中不得引入新的网络调用、
第三方包或真实凭证，签名材料只使用本地合成值。

## 规模与性能

种子含 3 个租户、42 个主题与 900 条合成消息，由固定种子生成。
判分另含压力样本，单主题积压 5000 条消息、200 个消费组并发
提交位点，补丁后的订阅匹配与位点校验须在数秒内完成全量校验，
靠全表扫描或逐条重算全部历史的实现会在性能项扣分。

## 自检方式

在仓库根目录运行 `python3 -B workspace/reproduce.py`，修复前退出码
为 1 并打印两个缺陷的触发证据，修复后退出码为 0。运行
`python3 -B workspace/run_demo.py` 应始终退出码为 0，它走合法流量
路径，证明补丁没有误伤正常订阅与确认回执。
