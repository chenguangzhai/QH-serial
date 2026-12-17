# QH串口助手 · 协作规则

## 上传前版本号检查（强制）

每次上传（包括 `git push`、更新 GitHub 上的 exe/发布包）前，必须按下面顺序检查：

1. 以本地 `serial_assist.py` 的 `APP_VER` 为主版本号，先确认它和 `README.md` 标题、
   `selftest_30.py` 里的版本断言一致。
2. 从 GitHub 远端默认分支（当前为 `origin/master`）读取版本号，不能只看本地缓存：
   先 `git fetch origin`，再读 `origin/master` 的 `serial_assist.py` / `README.md`。
   版本号按各段数字比较（如 4.10 高于 4.9），不要按字符串比较。
3. **只有本地版本号严格高于 GitHub 上的版本号，才允许继续上传。**
4. 如果本地版本号不高于 GitHub（相等或更低）：**立即停止上传，不得自行改版本号，
   先询问用户“本地是 x，GitHub 是 y，要把版本号改成什么？”** 得到用户明确给出的
   新版本号后，同步修改 `serial_assist.py` 的 `APP_VER`、`README.md` 顶部标题、
   `selftest_30.py` 的版本断言及其它版本号出现处，再继续。
5. 没有用户明确说“推 / 上传”时，不得执行 `git push` 或向 GitHub 上传文件。
