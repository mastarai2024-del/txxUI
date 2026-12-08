import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/html_lint.py"
SPEC = importlib.util.spec_from_file_location("html_lint", SCRIPT)
html_lint = importlib.util.module_from_spec(SPEC)
sys.modules["html_lint"] = html_lint
SPEC.loader.exec_module(html_lint)


CLEAN_PROTOTYPE = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8" />
  <title>设备网络配置交互原型</title>
  <style>
    /* 样式里的 S01 AI txxui 评审条件 不应触发误报 */
    .S01-card { display: flex; }
  </style>
</head>
<body>
  <!-- 内部注释：S01 参照旧版 补画 AI Skill txxprd -->
  <header id="S01" data-state="M02" class="ai-header">
    <h1>设备网络配置</h1>
    <button type="button" aria-label="返回上一页">返回</button>
  </header>
  <main>
    <p>当前连接状态：已接入无线网络（HTTPS01 / CSS01 / MAIL / DETAIL / v2.01）</p>
    <select name="scene">
      <option value="S01">首次连接</option>
      <option value="S02">已连接切换网络</option>
    </select>
    <input type="text" placeholder="请输入无线网络名称" />
    <input type="button" value="开始连接" />
  </main>
  <script>
    const STATE_MAP = {
      S01: "首次连接",
      M02: "无独立画板 · 参照旧版 · 补画 · 按需求文档",
      note: "AI Skill txxprd txxui 评审条件 功能演示"
    };
    console.log("<div>S09 补画</div>", STATE_MAP);
  </script>
</body>
</html>
"""


class HtmlLintTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.dir = Path(self.temp.name)

    def test_clean_prototype_ignores_script_style_comments_and_data_attrs(self):
        findings = html_lint.lint_html_text(CLEAN_PROTOTYPE, source="clean.html")
        self.assertEqual(findings, [])

    def test_detects_internal_state_and_todo_codes(self):
        html = """<!DOCTYPE html>
        <html>
          <head><title>P03 首页流程</title></head>
          <body>
            <div id="boardTag">S18/S19 弱网提示</div>
            <select><option>M04 删除确认</option></select>
            <p>关联项：C01、D08、F02、Q09</p>
          </body>
        </html>
        """
        findings = html_lint.lint_html_text(html, source="codes.html")
        matches = [f.match for f in findings if f.rule == "internal_code"]
        self.assertEqual(
            matches,
            ["P03", "S18", "S19", "M04", "C01", "D08", "F02", "Q09"],
        )

    def test_avoids_false_positives_on_embedded_ascii_tokens(self):
        html = """<!DOCTYPE html>
        <html><body>
          <p>接口协议 HTTPS01、资源包 CSS01、版本号 F001、型号 LS7、邮件 MAIL、详情 DETAIL</p>
          <p>普通中文文案：参考帮助说明、配置指南、网络状态详情</p>
        </body></html>
        """
        findings = html_lint.lint_html_text(html, source="safe.html")
        self.assertEqual(findings, [])

    def test_detects_internal_process_terms_and_hidden_modal_states(self):
        html = """<!DOCTYPE html>
        <html><body>
          <div class="tag">无独立画板 · 参照旧版布局（按需求文档补充）</div>
          <div class="modal" style="display: none;">
            <p>该弹层为补画状态，原只读画板未修改</p>
          </div>
          <template id="tpl">
            <span>需求补充状态 · 同源渲染 · 可编辑图层 · 桌面全量预览包</span>
          </template>
        </body></html>
        """
        findings = html_lint.lint_html_text(html, source="process.html")
        matches = {f.match for f in findings if f.rule == "internal_process_term"}
        self.assertEqual(
            matches,
            {
                "无独立画板",
                "参照",
                "按需求文档",
                "补画",
                "原只读画板",
                "需求补充状态",
                "同源渲染",
                "可编辑图层",
                "桌面全量预览包",
            },
        )

    def test_detects_ai_meta_terms_and_case_variants(self):
        html = """<!DOCTYPE html>
        <html><body>
          <p>由 AI 生成，遵循 txxprd 与 TxxUI 的 Skill 规范，由 Agent 校验（AI绘制-草稿）</p>
        </body></html>
        """
        findings = html_lint.lint_html_text(html, source="meta.html")
        matches = [f.match for f in findings if f.rule == "ai_meta_term"]
        self.assertEqual(matches, ["AI", "txxprd", "TxxUI", "Skill", "Agent", "AI"])

    def test_detects_redundant_demo_chrome_and_visible_attributes(self):
        html = """<!DOCTYPE html>
        <html><body>
          <aside class="bar">
            <span>评审条件</span>
            <button title="功能演示开关">演示栏</button>
            <input type="text" placeholder="按需求文档填写" />
            <input type="button" value="S02 下一步" />
            <button aria-label="评审开关">切换</button>
          </aside>
        </body></html>
        """
        findings = html_lint.lint_html_text(html, source="chrome.html")
        by_rule = {}
        for item in findings:
            by_rule.setdefault(item.rule, []).append((item.match, item.source_kind))
        self.assertIn(("评审条件", "text"), by_rule["demo_chrome_term"])
        self.assertIn(("功能演示", "attr:title"), by_rule["demo_chrome_term"])
        self.assertIn(("演示栏", "text"), by_rule["demo_chrome_term"])
        self.assertIn(("评审开关", "attr:aria-label"), by_rule["demo_chrome_term"])
        self.assertIn(("按需求文档", "attr:placeholder"), by_rule["internal_process_term"])
        self.assertIn(("S02", "attr:value"), by_rule["internal_code"])

    def test_ignore_term_option_exempts_explicit_business_term(self):
        html = "<html><body><h1>AI 语音助手设置</h1><p>S01 首页</p></body></html>"
        findings = html_lint.lint_html_text(html, ignore_terms=["AI"])
        self.assertEqual([(f.rule, f.match) for f in findings], [("internal_code", "S01")])

    def test_cli_pass_fail_json_and_missing_file_exit_codes(self):
        clean_file = self.dir / "clean.html"
        clean_file.write_text(CLEAN_PROTOTYPE, encoding="utf-8")

        bad_file = self.dir / "bad.html"
        bad_file.write_text(
            "<!DOCTYPE html><html><body><div>S01 评审条件 无独立画板</div></body></html>",
            encoding="utf-8",
        )

        res_pass = subprocess.run(
            [sys.executable, str(SCRIPT), str(clean_file)],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(res_pass.returncode, 0, res_pass.stdout + res_pass.stderr)
        self.assertIn("PASS", res_pass.stdout)

        res_fail = subprocess.run(
            [sys.executable, str(SCRIPT), "--json", str(bad_file)],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(res_fail.returncode, 1, res_fail.stdout + res_fail.stderr)
        payload = json.loads(res_fail.stdout)
        self.assertEqual(payload["status"], "FAIL")
        self.assertEqual(payload["violation_count"], 3)
        self.assertEqual(
            {item["rule"] for item in payload["findings"]},
            {"internal_code", "demo_chrome_term", "internal_process_term"},
        )

        res_multi = subprocess.run(
            [sys.executable, str(SCRIPT), str(clean_file), str(bad_file)],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(res_multi.returncode, 1)
        self.assertIn("FAIL", res_multi.stdout)
        self.assertIn("共检查 2 个 HTML 文件", res_multi.stdout)

        res_missing = subprocess.run(
            [sys.executable, str(SCRIPT), str(self.dir / "nonexistent.html")],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(res_missing.returncode, 2)


if __name__ == "__main__":
    unittest.main()
