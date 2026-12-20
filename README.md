# ZJUORA_prov_2027_simbench

simbenchmark `ZJUORA_prov_2027_simbench261219` · 基线算法 `simalgobase1219` · 自主航行与打捞算法选拔

仓库 `ZJUORA_prov_2027_simbench` 按版本发布。本版标签为 `261219`，下载时请使用同一标签下的两份压缩包。

把一段人工示教变成能在水下执行的策略。你可以重新估计航向、选择校位点、融合光电和图像，决定何时返航。每场从第一次下水开始计时 25 分钟，按实际抵达、绕泉、交物和露头情况计分。

**最终排名只看私有测试集。** 公开集用来排错和比较方法。别按公开样本或模拟器的固定表现特调策略。优先选择简单、能迁移、能解释的方案。提交说明应写清关键动作由哪些观测决定、换场要重测什么，以及一个失败例。

**[下载 261219](https://github.com/frankxucd0826-source/ZJUORA_prov_2027_simbench/releases/tag/261219)** · [参赛指南](sdk/README.md) · [传感器和动作接口](sdk/core/Benchmark/public/auv27.py) · [计分方法](sdk/core/Benchmark/public/计分方法.md) · [巡航示例](sdk/starter/policy/entry.py) · [整场示例](sdk/voyage/policy/entry.py)

## 先跑第一场

使用 Windows x64 电脑。首次下载两个同版本 ZIP，**解压到同一个空目录**，让 `Practice.cmd` 和 `runtime` 并排。无需安装 Python，无需真艇、网络或地图密钥。

| 文件 | 用途 |
|---|---|
| [auv2027-sdk.zip](https://github.com/frankxucd0826-source/ZJUORA_prov_2027_simbench/releases/download/261219/auv2027-sdk.zip) | 接口、题面、计分说明、巡航和整场示例、参考成绩 |
| [auv2027-practice-win64.zip](https://github.com/frankxucd0826-source/ZJUORA_prov_2027_simbench/releases/download/261219/auv2027-practice-win64.zip) | 离线运行库和 256 场公开练习环境 |
| [SHA256SUMS.txt](https://github.com/frankxucd0826-source/ZJUORA_prov_2027_simbench/releases/download/261219/SHA256SUMS.txt) | 下载校验值 |

在解压目录打开 PowerShell。

```powershell
.\Verify.cmd
.\Practice.cmd
```

打开终端提示的 `score.html`。默认示例只回放巡航。要浏览或克隆代码，可将同版本练习环境解到仓库的 `sdk` 下，再进入该目录操作。Windows x64 需要两个包才能实际跑题。

## 测自己的策略

把整场示例复制到练习区外。编辑 `my-team\policy\entry.py` 的 `Team`，在 `my-team\transfer.json` 写明迁移时需人工设置的量。复制命令只执行一次。

```powershell
Copy-Item .\voyage ..\my-team -Recurse
.\Measure.cmd ..\my-team\policy ..\my-team\transfer.json
.\Practice.cmd --case P01 --policy ..\my-team\policy --transfer ..\my-team\transfer.json
.\Practice.cmd --block 1 --jobs 4 --policy ..\my-team\policy --transfer ..\my-team\transfer.json
.\Practice.cmd --all --policy ..\my-team\policy --transfer ..\my-team\transfer.json
```

默认跑 P01，也可选 P01 至 P256。`--block` 可选 1 至 16，每组 16 场，适合小改动后的对照。单场和小组只看水上表现，完整 256 场给出百分制总分。默认串行，`--jobs 4` 可并行跑四场，比较资源分时保持并发数一致。结果目录里的 `profile.json` 应与登记的 `submission` 一致。`score.html` 用来看分项和工况，`score.json` 可做程序化比较，`client_01.log` 等记录自己策略的输出。另可[导入自己的示教](sdk/README.md)作个人练习。

公开赛程共 64 个独立环境。每个小组里，同一种工况让 A、A5、B、C 各跑一次，四艇分别示教。要比较两种艇型，请按同组同工况配对。姿态误差、先捞 A 或 C、B 点是否打点均做交叉安排。环境还会改变任务日定位、波流、光照、浑浊度和光电元件误差。公开集与私有集分开抽取。

## 你能改什么

- 算法在树莓派这一侧。示教时有 RTK 基站，浸水、遮挡和定位重捕仍会影响打点。任务时可能没有基站，也可能只有间歇差分或无定位。统一环境提供有误差的示教、艇体和地图、定位和惯性数据、压力、六路光电电压以及按需取得的图像。主控执行姿态、深度和推进器分配。你负责示教处理、推算、校位、搜索抓取和任务安排。
- 提交自己的 `policy` 和 `transfer.json`。可使用 AI 辅助。只用 SDK 传入的数据，禁止逆向练习环境、探测评测进程或按题号和样本指纹写分支。只在本机运行自己信任的策略。
- 公开组用于调试。选拔排名使用独立的 16 场私有考核。任务表现占 65 分，鲁棒性 15 分，操控 8 分，复杂度、迁移参数和计算资源各 4 分。
- 鲁棒性取四类工况中各自最差四分之一场次的平均效用。露头扣分超过任务得分时，水上净分为负。任务、鲁棒性和最终总分都保留负值。

## simalgobase1219 的两组基准

| 测试集 | 场次 | 算法总分 / 100 | 用途 |
|---|---:|---:|---|
| 公开 | 256 | **16.2707** | 本地自测 |
| 私有 | 16 | **13.9768** | 最终选拔 |

[两组基准数据](baseline.json) · 计分版本 `2027.2` · 策略登记 `7d06820e5933e2c026b05e445464ee4f465b3704f88a2116fb3619da4031a910`

协会参考策略先冻结代码、模型和迁移声明，再依次跑两组。策略计算失败也计入。若主机监控暂停整个作业，受影响的计时作废，原题重跑，取首个完整且未被主机暂停的结果，不能按得分重选。常规、无差分、定位异常、复杂水况四类等权。公开集每类 64 场。私有集每类 4 场，只公开总分。两组参考成绩以最多四路并发测得。两组均在同一 Windows x64 电脑上，用 CPython 3.13.17、本机回环和 Windows 作业对象计量。计量方法见[计分说明](sdk/core/Benchmark/public/计分方法.md)。请在同一台电脑、同一版本上比较改动。跨电脑的时延和资源分会有差别。

### 拆开看公开组

公开集四组等权场均水上净分为 **38.49**。下表的 A、C 交物按实际件数累计。随包两个示例均用于学习接口，和计算基准分的策略不同。

| 水况和定位 | 场均水上净分 | 绕泉达标 | A 交物 | C 交物 | 最终回收率 |
|---|---:|---:|---:|---:|---:|
| 常规 | 77.08 | 34/64 | 3 | 29 | 95% |
| 无差分 | 60.20 | 8/64 | 2 | 23 | 94% |
| 定位异常 | 20.41 | 14/64 | 0 | 8 | 69% |
| 复杂水况 | -3.73 | 1/64 | 0 | 4 | 27% |

[逐场数据](sdk/公开基准/score.json) · [离线成绩单](sdk/公开基准/score.html)（下载后用浏览器打开）。这是桌面仿真基准。树莓派 4B 的实时性、动力和实艇成功率需另行实测。

版本标识 `2027-8a3e9922434d351c`。依赖组件的许可与声明附在练习环境相应目录。
