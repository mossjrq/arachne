# 快代理隧道代理使用指南

## 账号信息

| 项目 | 值 |
|------|-----|
| 类型 | 隧道代理 |
| 用户名 | `t16939426309895` |
| 密码 | `knvssfh7` |
| SecretId | `uk3ws537ul0vf18mahc9` |
| SecretKey | `8tziyrm8lk4epkmje745wnaynj5vvgq4` |

## 隧道连接

| 项目 | 值 |
|------|-----|
| 隧道域名 | `a648.kdltpspro.com` |
| 端口 | `15818` |
| 认证方式 | 用户名密码 |

### Playwright 接入（本项目的标准方式）

```python
proxy_config = {
    "server": "a648.kdltpspro.com:15818",
    "username": "t16939426309895",
    "password": "knvssfh7"
}
browser = playwright.chromium.launch(proxy=proxy_config)
```

`common/browser.py` 的 `create_context()` 通过 `--proxy` 参数传入完整代理 URL：

```
http://t16939426309895:knvssfh7@a648.kdltpspro.com:15818
```

### 多通道（多 worker 并行）

密码后追加 `:通道号` 可指定不同通道，每个通道使用独立出口 IP：

```
通道1: http://t16939426309895:knvssfh7:1@a648.kdltpspro.com:15818
通道2: http://t16939426309895:knvssfh7:2@a648.kdltpspro.com:15818
通道3: http://t16939426309895:knvssfh7:3@a648.kdltpspro.com:15818
```

Playwright 中对应：

```python
# 通道 N
proxies = {
    "server": "a648.kdltpspro.com:15818",
    "username": "t16939426309895",
    "password": "knvssfh7:N"   # N = 通道号
}
```

**通道号不必连续**，用任意数字或字符串都行，系统会自动映射到实际通道并尽量均匀分配。

## API 管理

### 签名算法

```python
import hashlib, time

secret_id = "uk3ws537ul0vf18mahc9"
secret_key = "8tziyrm8lk4epkmje745wnaynj5vvgq4"

ts = str(int(time.time()))
sign = hashlib.md5((secret_id + ts + secret_key).encode()).hexdigest()

params = {"secret_id": secret_id, "signature": sign, "timestamp": ts}
```

### 常用 API

| 用途 | URL | 方法 |
|------|-----|------|
| 查询隧道当前IP | `https://dev.kdlapi.com/api/tpscurrentip` | GET |
| 立即更换隧道IP | `https://dev.kdlapi.com/api/changetpsip` | GET |
| 获取隧道代理IP | `https://dev.kdlapi.com/api/gettps` | GET |
| 获取账户余额 | `https://dev.kdlapi.com/api/getaccountbalance` | GET |
| 获取订单列表 | `https://dev.kdlapi.com/api/getaccountorders` | GET |

所有 API 需带 `secret_id`、`signature`、`timestamp` 参数。

## 注意事项

1. **关闭 keep-alive**：HTTP 请求加 `Connection: close` 头，避免连接复用导致不能切换 IP
2. **频率限制**：默认 5 次/秒，超频返回 441 错误
3. **换 IP 周期**：购买时设定的周期自动切换；也可通过 API 手动换 IP（每个周期内最多 2 次）
4. **锁定 IP**：密码后加 `:${任意字符串}` 可锁定同一 IP 30 秒，适合需要多请求用同一 IP 的场景
5. **白名单**：最多 50 个 IP；用户名密码方式不限 IP 数量

## 官方文档

- API 接口：https://www.kuaidaili.com/doc/api/
- 隧道代理开发手册：https://www.kuaidaili.com/doc/dev/tps/
- HTTP 隧道代码样例：https://www.kuaidaili.com/doc/dev/sdk_tps_http/
