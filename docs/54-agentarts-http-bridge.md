# AgentArts HTTP Runtime 妗ユ帴瀹炵幇涓庤瘖鏂紙2026-12-03锛?
> 鍒嗘敮锛歚feat/agentarts-http-bridge`
> 鐘舵€侊細**妗ユ帴浠ｇ爜涓庢湰鍦版祴璇曞畬鎴愶紱鐪熷疄璋冪敤宸茬‘璁ゅ埌鈥淚AM 鎺堟潈鈥濊繖涓€灞傦紝绾夸笂浠?local銆?*

## 1. 缁撹鍏堣

褰撳墠杩愯鏃?`managed-weavetime-planner-v0` 鏄?**Managed Agent**锛屼笉鏄珮浠ｇ爜杩愯鏃躲€?
姝ｇ‘鏁版嵁闈㈡槸锛?
```text
POST /runtimes/managed-weavetime-planner-v0/invocations/v1/chat/completions
Body: {"query":"..."}
Response: SSE锛坈hat.delta / chat.final / chat.error锛?```

涓嶆槸锛?
```text
POST /runtimes/.../invocations      # 楂樹唬鐮佽繍琛屾椂
Body: {"input":"hello"}
```

褰撳墠鐪熷疄璋冪敤杩斿洖 401锛屽師鍥犱笉鏄?URL銆佷笉鏄姹備綋銆佷笉鏄鍚嶇畻娉曪紝鑰屾槸锛?
**IAM 鐢ㄦ埛 `li-danyang` 娌℃湁琚垎閰嶅埌 AgentArts 宸ヤ綔绌洪棿 / 缂哄皯 AgentArts 鏉冮檺銆?*

## 2. 鐩存帴璇佹嵁

### 2.1 缃戝叧绛惧悕鏄湁鏁堢殑

鍚屼竴涓?V11 绛惧悕璇锋眰锛?
| 鐩爣 | 缁撴灉 | 璇存槑 |
|---|---|---|
| `managed-does-not-exist-zzz` 鐨?`/invocations/v1/chat/completions` | **404** `No matching policy found` | 绛惧悕宸查€氳繃缃戝叧锛屽け璐ュ湪鈥滄壘涓嶅埌杩愯鏃剁瓥鐣モ€?|
| `managed-weavetime-planner-v0` 鐨勫悓涓€璺緞 | **401** `Authentication failed!` | 绛栫暐鍖归厤鎴愬姛锛屽け璐ュ湪杩愯鏃跺叆绔欒璇?|

濡傛灉绛惧悕閿欒锛屼袱涓姹傞兘搴旇鍦ㄧ鍚嶉樁娈靛け璐ワ紱瀹為檯涓嶅瓨鍦ㄧ殑杩愯鏃惰繑鍥?404锛岃鏄?V11 绛惧悕鍜?Header 鏍煎紡姝ｇ‘銆?
### 2.2 杩愯鏃跺叆绔欒璇佺‘瀹炴槸 IAM

鐢?AK/SK 鍙鏌ヨ AgentIdentity锛?
```text
GET https://agent-identity.cn-southwest-2.myhuaweicloud.com/v1/workload-identities
鈫?200
```

杩斿洖锛?
```json
{
  "name": "agent-managed-weavetime-planner-v0",
  "urn": "agentIdentity:cn-southwest-2:01a1...b6d:workloadIdentity:workloadIdentityDirectory/default/agent-managed-weavetime-planner-v0",
  "authorizer_type": "IAM",
  "api_key_secret": null
}
```

- `authorizer_type = IAM`锛屾墍浠?*涓嶆槸 API Key 鍏ョ珯**锛?- `api_key_secret = null`锛屽伐浣滆礋杞借韩浠芥病鏈夊叆绔?API Key锛?- 鍙瓨鍦ㄤ竴涓?`maas-key` API Key 鎻愪緵鑰咃紝鏄粰妯″瀷鍑虹珯鐢ㄧ殑锛屼笉鏄繍琛屾椂鍏ョ珯銆?
鍙﹀灏濊瘯鐢ㄥ伐浣滆礋杞借闂护鐗屼唬鏇?AK/SK锛?
```text
POST https://agent-identity.cn-southwest-2.myhuaweicloud.com/v1/workload-access-token
鈫?403 AgentIdentityDirectoryService.1003
{"error_msg":"workload identity is managed by a service and cannot retrieve an access token."}
```

璇存槑杩欎釜宸ヤ綔璐熻浇韬唤鐢?AgentArts 鏈嶅姟鎵樼锛屼笉鑳界敱鐢ㄦ埛渚ф崲鍙栬闂护鐗岋紱鍙兘璧?IAM AK/SK銆?
### 2.3 AK/SK 涓庤繍琛屾椂鍦ㄥ悓涓€璐﹀彿

IAM 鍙鏌ヨ锛?
```text
GET https://iam.cn-southwest-2.myhuaweicloud.com/v3.0/OS-CREDENTIAL/credentials
鈫?user_id = 01a1...04b8
GET .../v3.0/OS-USER/users/{user_id}
鈫?name = li-danyang
鈫?domain_id = 01a1...b6d
鈫?is_domain_owner = false
```

`domain_id` 涓庤繍琛屾椂宸ヤ綔璐熻浇韬唤 URN 涓殑璐﹀彿 ID **瀹屽叏涓€鑷?*锛屾帓闄も€淎K/SK 灞炰簬鍙︿竴涓处鍙封€濄€?
### 2.4 AgentArts 鎺у埗闈㈡槑纭鈥滄湭鍒嗛厤鈥?
```text
GET https://agentarts.cn-southwest-2.myhuaweicloud.com/v1/core/runtimes
Authorization: SDK-HMAC-SHA256锛堟帶鍒堕潰绠楁硶锛?鈫?403
{"error_code":"AgentArts.00000144","error_msg":"Current user is unassigned, access denied"}
```

娉ㄦ剰锛?
- 鎺у埗闈㈢敤 `SDK-HMAC-SHA256`锛涚敤 V11 浼氭姤 `APIGW.0301 Authorization format is incorrect`锛?- 鏁版嵁闈紙杩愯鏃讹級鐢?`V11-HMAC-SHA256` + `UNSIGNED-PAYLOAD`锛?- 鎺у埗闈㈣兘璇嗗埆绛惧悕浣嗚繑鍥炩€渦nassigned鈥濓紝璇存槑 IAM 韬唤鏈夋晥锛岀己鐨勬槸 AgentArts 宸ヤ綔绌洪棿/鏉冮檺銆?
## 3. 鍥犳闇€瑕佷富璐﹀彿鍋氫袱浠朵簨

褰撳墠 AK/SK 鏄?IAM 鐢ㄦ埛 `li-danyang`锛屼笉鏄处鍙锋牴鐢ㄦ埛銆傝涓昏处鍙凤紙domain owner锛夊畬鎴愶細

1. **IAM 鎺堟潈**锛氱粰 `li-danyang` 鎺堜簣 `AgentArtsFullAccessPolicy`锛堟垨鍖呭惈杩愯鏃惰皟鐢ㄦ潈闄愮殑绛変环绛栫暐锛夈€?2. **AgentArts 宸ヤ綔绌洪棿鎴愬憳**锛氬湪 AgentArts 鎺у埗鍙版妸 `li-danyang` 鍔犲叆杩愯鏃舵墍鍦ㄥ伐浣滅┖闂达紙URN 涓槸 `default`锛夈€?
鎴栬€咃紝鐩存帴鐢?*璐﹀彿鏍圭敤鎴风殑 AK/SK**锛堟湁鍏ㄩ儴鏉冮檺锛夊～鍏ユ湰鍦扮幆澧冩枃浠躲€?
鏉冮檺淇ソ鍚庯紝涓嶉渶瑕佹敼浠ｇ爜锛岀洿鎺ラ噸璺戯細

```powershell
cd D:\huawei-ict\Ycubed_WeaveTime
python bridge\probe_runtime.py --env-file D:\huawei-ict\agentarts.local.env
```

## 4. 鏂版ˉ瀹炵幇

鏂板 `bridge/agentarts_http_client.py`锛?
- 涓ょ鏁版嵁闈細
  - `managed_chat`锛歚/invocations/v1/chat/completions` + `{"query":...}`锛?  - `runtime`锛歚/invocations` + `{"input":...}`銆?- 閴存潈锛?  - `api_key`锛歚Authorization: Bearer ...`
  - `iam`锛歏11-HMAC-SHA256 + `X-Sdk-Content-Sha256: UNSIGNED-PAYLOAD`
  - `none`锛氫粎娴嬭瘯
- 鍝嶅簲锛?  - Managed Agent SSE锛歚chat.delta` 鎷兼帴銆乣chat.final` 鍏滃簳銆乣chat.error` 鎶涢敊銆乣chat.ask_user_question` 杞緞娓咃紱
  - 鏅€?JSON锛歚output` / `result` / 濂戠害瀵硅薄锛?  - 2xx 浣嗘棤濂戠害 鈫?`not_run`锛屼笉浼€犺鍒掞紱
  - 401/5xx/绌哄搷搴?鍧?JSON 鈫?鎶涢敊锛屾ˉ杩斿洖 502銆?- `/plan` 瀵瑰濂戠害涓嶅彉銆?
`chat_flow.chat_turn` 鍦?`PLAN_UPSTREAM_MODE=proxy` 鏃讹細

- 璋冪敤妗?`/plan` 鈫?AgentArts锛?- 鐢ㄨ繑鍥炵殑 `tasks/schedule_draft/validation_result` 寤虹珛 proposal锛?- proposal 鏍囪 `source=agentarts`锛?- 纭鏃跺彧鏍￠獙骞跺啓鍏ヨ繑鍥炵殑璁″垝锛屼笉鍐嶈皟鐢ㄦ湰鍦?Scheduler锛?- local 妯″紡淇濇寔涓嶅彉銆?
## 5. 娴嬭瘯

```text
bridge:  23 tests OK
backend: 274 tests OK
```

鏂板/瑕嗙洊锛?
- 妗ユ帴绔埌绔細`/plan` 鈫?`agentarts_http_client` 鈫?鏈湴 Managed Agent HTTP 妗╋紝楠岃瘉鐪熷疄璺緞銆乣query` 璇锋眰浣撱€丼SE 濂戠害瑙ｆ瀽锛涗笂娓?401 鈫?妗?502銆?- Managed Agent 璺緞銆乣query` 璇锋眰浣擄紱
- `chat.delta` 鍒嗙墖鎷兼帴鎴愬绾︼紱
- `chat.error` 涓嶅緱鍋囨垚鍔燂紱
- `chat.ask_user_question` 杞緞娓咃紱
- 鏅€?JSON / 鏅€?SSE / 401 鑴辨晱 / 缂?API Key / 鍧?JSON锛?- proxy `/api/chat` 鎴愬姛纭鍐欏叆锛涗笂娓?500 鍥炴粴銆佷换鍔℃暟涓?0銆?
## 6. 杩愯鏂瑰紡

瑙?`bridge/HTTP.md`銆傛湰鍦扮幆澧冩枃浠舵ā鏉匡細

```text
D:\huawei-ict\agentarts.local.env.example
```

涓嶈鎻愪氦銆佷笉瑕佸彂缇ゃ€佷笉瑕佹埅鍥俱€?
## 7. 浠嶉樆濉?
- IAM 鐢ㄦ埛 `li-danyang` 鏈垎閰?AgentArts 宸ヤ綔绌洪棿/鏉冮檺锛岀湡瀹炴暟鎹潰 401锛?- 缃戠珯 `1.95.90.149:80/8000` 浠庡綋鍓嶈瘖鏂幆澧冧笉鍙揪锛岀綉绔欑鍒扮楠岃瘉闇€瑕佸彲杈剧綉缁滐紱
- 鍦ㄨ繖涓ら」瀹屾垚鍓嶏紝涓嶅垏鎹㈢嚎涓?proxy锛屼笉鏍団€淎gentArts 涓庣綉绔欏悗绔凡鑱旈€氣€濄€?

