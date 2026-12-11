# 贡献与维护

Baton 维护三条入口：参与者按 [SKILL.md](SKILL.md) 协作，使用者通过[快速开始](docs/quickstart.md)和[工具参考](docs/tools.md)操作，开发者从具体脚本和测试定位行为。

## 按问题找代码

| 要修改的行为 | 从哪里开始 |
| --- | --- |
| 轮次选择与共享目录校验 | [validate_round.py](scripts/validate_round.py)、`tests/test_rounds.py`、[轮次描述示例](docs/round.example.json) |
| 恢复记录与只读预览 | [check_resume.py](scripts/check_resume.py)、`tests/test_resume.py` 和 `tests/test_legacy_preview.py` |
| 观察与收尾证据 | [quiet_window_watch.py](scripts/quiet_window_watch.py)、[check_closeout.py](scripts/check_closeout.py)、`tests/test_closeout.py` |
| 生成和校验 Skill 目录 | [stage_skill.py](scripts/stage_skill.py)、`tests/test_stage_skill.py` |
| 消息归属与提醒计划 | [attribution.py](scripts/attribution.py)、[shutdown_plan.py](scripts/shutdown_plan.py)、`tests/test_runtime.py` |

## 核对和交接改动

1. 用最小输入说明问题、实际结果和预期结果。工具问题附命令以及对应的 JSON 事件和退出码。
2. 从正常入口修改。参数、状态字段或退出码有变化时，同步[工具参考](docs/tools.md)和相关示例。
3. 从完整源码目录运行以下检查。交接时写出改动入口、使用者看得到的差异和实际通过的检查。

```sh
python -B -m unittest discover -s tests
python -B scripts/validate_package.py
```

维护源码时保持 [VERSION](VERSION)、Skill 元数据和[版本记录](CHANGELOG.md)一致。版本变更和配套文档沿 `main` 提交。
