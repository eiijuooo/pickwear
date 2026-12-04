"""Presentation contracts; fixtures are test data, never operating results."""
from pathlib import Path
import ast
import os
import unittest
from unittest.mock import patch
from dashboard import presentation as ui
from dashboard.report_tabs import matrix_color


class DashboardDesignTests(unittest.TestCase):
    def test_missing_and_zero_are_distinct(self):
        self.assertEqual(ui.number(None),'미확인')
        self.assertEqual(ui.number(0),'0')
        self.assertEqual(ui.number(float('nan')),'미확인')
        self.assertEqual(ui.number(10246,0),'10,246')

    def test_scores_only_format_supplied_values_and_escape(self):
        result=ui.score_html({'<img onerror=x>':.125,'원점수':-1.25,'미측정':None})
        self.assertIn('0.125',result);self.assertIn('-1.25',result)
        self.assertIn('미확인',result);self.assertNotIn('<img',result)

    def test_dynamic_persona_ratio_and_color_are_safe(self):
        result=ui.persona_html([{'key':'custom','name':'<script>x</script>','color':'red;url(secret)'}],{'custom':.25})
        self.assertIn('25.0%',result);self.assertIn('width:25.00%',result)
        self.assertIn(ui.ACCENT,result);self.assertNotIn('url(',result);self.assertNotIn('<script>',result)

    def test_missing_persona_ratio_not_zero_label(self):
        result=ui.persona_html([{'key':'new','name':'새 항목','color':'#123456'}],{})
        self.assertIn('미확인',result);self.assertIn('#123456',result)

    def test_badge_unknown_does_not_claim_pass(self):
        with patch.object(ui.st,'markdown') as render:
            ui.status(None)
        self.assertIn('미확인',render.call_args.args[0]);self.assertNotIn('통과',render.call_args.args[0])

    def test_matrix_is_only_display_color(self):
        self.assertIn('#f6f6f4',matrix_color(float('nan')))
        self.assertIn('#29574c',matrix_color(1.0))
        self.assertNotEqual(matrix_color(.2),matrix_color(.9))

    def test_only_font_assets_and_no_prototype_imports(self):
        files={p.name for p in Path('dashboard/static').rglob('*') if p.is_file()}
        self.assertEqual(files,{'PretendardVariable.woff2','Pretendard-LICENSE.txt'})
        self.assertIn('SIL OPEN FONT LICENSE',Path('dashboard/static/fonts/Pretendard-LICENSE.txt').read_text())
        for file in Path('dashboard').glob('*.py'):
            source=file.read_text(encoding='utf-8');ast.parse(source)
            for forbidden in ('recommendationReport','operationsDemo','metricsDemo','PW-','iframe'):
                self.assertNotIn(forbidden,source)
            self.assertLessEqual(len(source.splitlines()),500)

    def test_css_keeps_focus_and_narrow_access_and_local_font(self):
        css=Path('dashboard/styles.css').read_text()
        self.assertIn('app/static/fonts/PretendardVariable.woff2',css)
        self.assertNotIn('https://',css)
        self.assertIn(':focus-visible',css);self.assertIn('overflow-x:auto',css)
        self.assertIn('@media(max-width:640px)',css)

    def test_docker_allowlist_excludes_zip_images_and_only_serves_static(self):
        docker=Path('dashboard/Dockerfile').read_text();ignore=Path(os.environ.get('DASHBOARD_DOCKERIGNORE_FILE','.dockerignore')).read_text()
        self.assertIn('--server.enableStaticServing=true',docker)
        self.assertIn('!dashboard/static/fonts/PretendardVariable.woff2',ignore)
        self.assertNotIn('!tmp/',ignore);self.assertNotIn('!dashboard/static/images',ignore)

    def test_outfit_initial_and_failed_render_are_distinct(self):
        from streamlit.testing.v1 import AppTest
        script="from dashboard.outfit_tab import render\nrender()"
        initial=AppTest.from_string(script).run()
        self.assertFalse(initial.exception)
        self.assertIn('코디 실행 전입니다.',[x.value for x in initial.info])
        initial.session_state['outfit']=None
        initial.session_state['outfit_input']={'budget':200000}
        failed=initial.run()
        self.assertFalse(failed.exception)
        self.assertIn('직전 코디 요청이 실패했습니다. 위 오류 내용을 확인하세요.',[x.value for x in failed.error])
        self.assertNotIn('코디 실행 전입니다.',[x.value for x in failed.info])


if __name__=='__main__':unittest.main()
