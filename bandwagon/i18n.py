"""bandwagon.i18n

다국어 문자열(STRINGS, ko/en 키셋 일치) + tr() + 언어 전역 상태.
주의: 다른 모듈은 절대 'from .i18n import CURRENT_LANG'로 값을 스냅샷하지
말 것. 런타임에 바뀌므로 i18n.tr()/i18n.set_lang()/i18n.CURRENT_LANG으로
참조해야 언어 전환이 동작한다.

(BandWagon v1.1을 모듈로 분할한 것 — 동작은 원본과 동일.)
"""
import os, json
from pathlib import Path


_LANG_SETTING_PATH = Path(os.path.expanduser("~")) / ".bandwagon_lang.json"


def load_lang_setting():
    """저장된 언어 설정을 읽는다. 없으면 OS 로캘로 추정, 실패하면 'en'."""
    try:
        if _LANG_SETTING_PATH.exists():
            data = json.loads(_LANG_SETTING_PATH.read_text(encoding="utf-8"))
            if data.get("lang") in ("ko", "en"):
                return data["lang"]
    except Exception:
        pass
    try:
        import locale
        loc = (locale.getdefaultlocale()[0] or "").lower()
        return "ko" if loc.startswith("ko") else "en"
    except Exception:
        return "en"


def save_lang_setting(lang):
    try:
        _LANG_SETTING_PATH.write_text(json.dumps({"lang": lang}), encoding="utf-8")
    except Exception:
        pass  # 저장 실패해도(권한 등) 앱 동작에는 영향 없음


CURRENT_LANG = load_lang_setting()  # "ko" 또는 "en" — tr()이 참조하는 전역 상태


STRINGS = {
    "ko": {
        "ribbon_tip_western": "가시광·UV 합성을 만들거나 기존 합성 파일을 분석 화면으로 엽니다. 현재 작업은 유지됩니다.",
        "quant_workflow_hint": "사진에서 밴드를 누르고 후보를 확인하세요. BSA 밴드를 누르면 다른 표준의 가까운 후보도 표시합니다.",
        "quant_lane_tip": "정량 표준으로 사용할 레인을 선택합니다. 이미지에서 눌러도 선택됩니다.",
        "quant_amount_tip": "선택한 BSA 레인에 넣은 단백질 양입니다. 지정 버튼으로 적용합니다.",
        "quant_assign": "BSA 지정·적용",
        "quant_assign_tip": "선택 레인을 BSA 표준으로 지정하고 입력한 양으로 정량을 다시 계산합니다. Ctrl+Z로 되돌릴 수 있습니다.",
        "quant_remove": "일반 샘플로 변경",
        "quant_remove_tip": "선택한 BSA 레인을 일반 샘플로 되돌립니다. 마커 설정은 바꾸지 않습니다.",
        "quant_invalid_standards": "표준곡선에는 서로 다른 BSA 양과 측정값이 필요합니다. 선택한 밴드와 표준량을 확인하세요.",
        "quant_to_results": "MW 결과로 돌아가기 →",
        "edit_result_lane": "이 레인 조정",
        "return_to_results": "결과로 돌아가기 →",
        "redetect_to_results": "다시 검출하고 결과 보기 →",
        "quant_to_results_tip": "BSA 설정을 유지하고 MW 결과·복사·저장 화면으로 돌아갑니다.",
        "workflow_corners_incomplete": "원근 자르기를 적용하려면 모서리 4개를 모두 지정하세요. 편집 취소 후 이동도 가능합니다.",
        "workflow_export_stale": "이전 검출 결과는 내보내지 않았습니다. 바뀐 조건으로 밴드를 다시 검출한 뒤 복사·저장하세요.",
        "tool_orientation": "회전·뒤집기",
        "tool_shape": "곡률·기울기",
        "workflow_options": "환경설정",
        "workflow_options_tip": "마커 프리셋 관리, 언어, 사용법, 만든이와 업데이트를 엽니다.",
        "marker_number_label": "마커 레인 번호 (왼쪽부터)",
        "marker_number_invalid": "마커로 지정한 {n}번 레인이 없습니다. 검출된 {count}개 레인 중에서 다시 선택하세요.",
        "marker_prepare_hint": "검출 전에 프리셋과 마커 레인 번호를 정할 수 있습니다. 밴드 개수가 맞으면 검출 직후 kDa를 계산하고, 다르면 대응을 확인합니다.",
        "workflow_prepare": "이미지 준비",
        "workflow_files": "파일관리",
        "workflow_analysis": "밴드 분석",
        "workflow_to_prepare": "다음: 이미지 준비 →",
        "workflow_to_adjust_lanes": "다음: 레인 조정 →",
        "workflow_to_lane_list": "다음: 이름·유형 지정 →",
        "result_all_lanes": "전체",
        "peak_integration": "피크 적분 기준선",
        "peak_area_method": "피크 면적 계산",
        "peak_area_sum": "픽셀 합 (기본)",
        "peak_area_trapezoid": "사다리꼴 적분",
        "peak_area_simpson": "Simpson 적분",
        "peak_area_pchip": "단조 3차 보간 적분 (PCHIP)",
        "peak_area_gaussian": "Gaussian 피팅",
        "peak_area_lorentzian": "Lorentzian 피팅",
        "peak_area_pseudo_voigt": "Pseudo-Voigt 피팅",
        "peak_fit_options": "피크 피팅 설정",
        "peak_fit_center_shift": "중심 이동 허용치",
        "peak_fit_fixed_center": "검출 중심 고정",
        "peak_fit_min_width": "최소 반높이 폭 (FWHM)",
        "peak_fit_max_width": "최대 반높이 폭 (FWHM)",
        "peak_fit_auto_width": "자동 (검출 범위)",
        "peak_fit_min_r2": "최소 피팅 R²",
        "peak_fit_loss": "피팅 오차",
        "peak_fit_linear": "최소제곱",
        "peak_fit_soft_l1": "이상치 영향 줄이기 (Soft L1)",
        "peak_fit_robust_percent": "이상치 완화 기준 (% 피크 높이)",
        "peak_fit_mix_percent": "Lorentzian 높이 비중",
        "peak_fit_auto_mix": "자동 추정",
        "peak_fit_failed": "피팅 조건 미충족 · 피크 면적 없음",
        "peak_fit_invalid_width": "최대 FWHM은 최소 FWHM보다 커야 합니다.",
        "peak_fits_failed": "{n}개 피크 피팅 실패",
        "peak_fit_profile": "밴드 {band} · 녹색: 피팅 곡선 · R² {r2:.3f}",
        "peak_baseline_linear": "양끝 연결 (기본)",
        "peak_baseline_mean": "양끝 평균 (수평)",
        "peak_baseline_minimum": "양끝 중 낮은 값 (수평)",
        "export_text_size": "글자 크기",
        "export_preview_zoom": "미리보기 확대",
        "export_save_file_action": "PNG/JPG로 저장…",
        "export_save_failed": "이미지를 저장하지 못했습니다: {error}",
        "workflow_select_lane_hint": "이미지에서 레인을 선택하면 이름과 폭을 확인할 수 있습니다.",
        "workflow_selected_lane": "선택: {name}\n왼쪽 {left}px · 오른쪽 {right}px · 폭 {width}px",
        "marker_review_here": "마커 밴드 연결 확인",
        "marker_review_counts": "{name}: 검출 {detected}개 / 프리셋 {expected}개. 검출 조건을 조정하거나 여기서 밴드 연결을 확인하세요. 앞 단계로 돌아갈 필요는 없습니다.",
        "workflow_lanes": "레인 지정",
        "workflow_marker": "밴드 검출·확인",
        "experimental_features": "실험실 기능",
        "vertical_lane_names": "레인 이름 세로 표시",
        "quant_pick_band": "정량에 사용할 밴드를 선택하세요",
        "quant_review_lane": "레인 · 표준량",
        "quant_review_status": "상태",
        "quant_review_mw": "추정 MW",
        "quant_review_status_mw": "상태 · MW",
        "quant_review_signal": "측정값",
        "quant_review_est": "추정량",
        "quant_review_std_tag": "표준",
        "quant_result_title": "정량 결과",
        "quant_copy_result": "결과 복사",
        "quant_result_copied": "정량 결과를 클립보드에 복사했습니다.",
        "quant_candidate": "확인 대기",
        "quant_single_candidate": "후보 1개 · 미확인",
        "quant_confirmed": "확인됨",
        "quant_no_band": "밴드 미검출",
        "quant_confirm": "후보 확인·적용",
        "quant_cancel_review": "후보 취소",
        "quant_review_pending": "점선으로 표시된 후보를 확인한 뒤 정량에 사용하세요.",
        "quant_two_levels": "표준량이 두 수준뿐이라 직선성은 검증할 수 없습니다.",
        "quant_review_details": "{status} · 레인 폭 {width} px",
        "quant_review_region": "적분 Y {top}–{bottom} px",
        "quant_profile_hint": "밴드 {band} · 점선: 기준선 / 색칠: 피크 면적",
        "quant_unrecorded": "미기록",
        "quant_mass": "투입 질량",
        "quant_sample_inputs": "시료 투입량·희석 정보",
        "quant_sample_load": "투입 부피 (µL)",
        "quant_sample_dilution": "희석배수 (원액 = 1)",
        "quant_sample_group": "동일 시료 그룹",
        "quant_group_hint": "같은 원시료에는 같은 이름",
        "quant_save_sample": "시료 정보 적용",
        "quant_invalid_dilution": "희석배수는 1 이상 또는 미기록으로 입력하세요.",
        "quant_stock_conc": "원액 환산 {conc:.3g} mg/mL (BSA 기준)",
        "quant_dilution_spread": "{group}: 유효 희석본 {count}개, {low:.3g}–{high:.3g} mg/mL (최대/최소 {ratio:.2f}배)",
        "quant_missing_standard": "정량 보류: {lanes}. 이 레인에서 밴드를 검출·선택하거나 BSA 표준 지정을 해제하세요.",
        "quant_bsa_pending": "BSA 농도·부피 입력 필요: {lanes}. 레인을 고르고 농도와 부피를 입력한 뒤 'BSA 지정·적용'을 누르세요.",
        "quant_bsa_unentered": "농도·부피 입력 필요",
        "quant_bsa_enter_hint": "BSA로 지정한 레인의 농도(mg/mL)와 부피(µL)를 입력하고 'BSA 지정·적용'을 누르세요. 적용하면 다음 미입력 BSA 레인으로 이동합니다.",
        "marker_kind_hint": "마커 기준값을 저장했습니다. 밴드 검출 시 자동으로 연결합니다.",
        "bsa_kind_hint": "BSA 레인으로 지정했습니다. 농도·부피는 3단계 'BSA 정량'에서 입력합니다.",
        "marker_candidate": "민감도 {value}: 프리셋과 같은 {count}개 검출. 실제 마커 위치를 확인하세요.",
        "workflow_results": "결과·내보내기",
        "workflow_file_tip": "파일 열기·저장, 메모, 웨스턴블롯 및 앱 설정을 엽니다.",
        "workflow_back": "← 이전",
        "workflow_crop_hint": "젤 영역을 드래그하세요. Enter로 자르기 적용 · Esc로 취소",
        "workflow_define_hint": "레인 수를 맞추고 자동 검출을 누르세요. 검출 후 경계를 드래그해 폭을 조정할 수 있습니다.",
        "workflow_redetect_here": "설정이 바뀌었습니다. 이 화면에서 밴드 검출을 다시 누르세요.",
        "workflow_back_tip": "작업 내용을 유지하고 이전 단계로 돌아갑니다.",
        "workflow_to_lanes": "다음: 레인 지정 →",
        "workflow_to_marker": "다음: 밴드 검출·확인 →",
        "workflow_to_results": "다음: 결과 확인 →",
        "workflow_empty_hint": "이미지를 열거나 붙여넣어 시작하세요. 프로젝트 파일도 열 수 있습니다.",
        "workflow_prepare_hint": "방향을 맞추고 젤을 자른 뒤 곡률·기울기를 보정하세요. 조정값은 즉시 반영되며 Ctrl+Z로 되돌릴 수 있습니다.",
        "workflow_lanes_hint": "레인 위치와 폭을 잡고 레인 목록에서 이름과 유형을 지정하세요. 마커를 선택하면 오른쪽에서 기준값을 설정합니다.",
        "workflow_marker_hint": "Shift+드래그: 밴드 추가 · 우클릭 또는 선택 후 Delete: 제외 · Ctrl+Z: 되돌리기",
        "workflow_results_hint": "이미지에서 레인·밴드를 고르면 해당 결과로 이동합니다. 복사 옵션에서 내보낼 항목을 선택하세요.",
        "workflow_detect_hint": "레인을 지정하고 밴드 검출을 실행하세요. 상단 단계는 언제든 자유롭게 이동할 수 있습니다.",
        "workflow_stale_hint": "이미지·레인·검출 설정이 바뀌었습니다. 레인·밴드 확인으로 돌아가 밴드를 다시 검출하세요.",
        "workflow_pending_title": "편집 중인 미리보기",
        "workflow_pending_text": "자르기·원근 모서리 또는 기준선 편집이 아직 적용되지 않았습니다. 계속하기 전에 어떻게 할까요?",
        "workflow_apply_continue": "적용하고 이동",
        "workflow_discard_continue": "편집 취소 후 이동",
        "wb_bright_bands": "UV: 어두운 배경의 밝은 밴드",
        "wb_bright_bands_hint": "UV 밴드가 밝으면 체크하세요. 흰 배경의 검은 밴드 사진은 해제하세요. 합성할 신호를 선택하고 분석 영상은 어두운 밴드 기준으로 변환합니다.",
        "autosave_failed": "자동 저장에 실패했습니다. Ctrl+S로 작업을 저장해 주세요.",
        "recovery_title": "저장하지 않은 작업 복구",
        "recovery_question": "{source}\n{time}에 자동 저장한 작업이 있습니다. 복구할까요?\n예: 복구 / 아니요: 사본 삭제 / 취소: 다음에 결정",
        "recovery_window_title": "복구한 작업 (새로 저장 필요)",
        # MarkerDialog
        "marker_dialog_title": "마커 MW 입력 (kDa)",
        "preset_label": "프리셋:",
        "preset_manual_entry": "직접 입력",
        "preset_manage_btn": "관리…",
        "marker_hint_default": "검출된 밴드 {n}개. 위에서 아래 순서로 분자량을 입력하세요 (kDa).",
        "marker_hint_matched": "'{name}' 적용 — 밴드 {n}개가 일치해 자동으로 채웠습니다. 필요하면 값을 직접 수정할 수 있습니다.",
        "marker_hint_mismatch": "'{name}'은 밴드 {preset_n}개인데 검출된 밴드는 {n}개입니다. 각 밴드가 프리셋의 몇 번째 값에 해당하는지 직접 골라주세요.",
        "preset_match_row_label": "  밴드 {n} 매칭:",
        # MarkerPresetManager
        "preset_manager_title": "마커 프리셋 관리",
        "preset_col_name": "이름",
        "preset_col_bands": "밴드(kDa, 큰->작은 순)",
        "preset_add_btn": "추가…",
        "preset_remove_btn": "선택 삭제",
        "preset_add_title": "프리셋 추가",
        "preset_add_name_label": "프리셋 이름:",
        "preset_add_mw_label": "분자량을 큰 것부터 작은 것 순서로, 쉼표로 구분해 입력 (예: 250,130,95,70,55,35,25,15):",
        "input_error_title": "입력 오류",
        "preset_mw_parse_error": "숫자를 쉼표로 구분해 입력해주세요.",
        "preset_export_btn": "내보내기…",
        "preset_import_btn": "가져오기…",
        "preset_export_dialog_title": "마커 프리셋 내보내기",
        "preset_import_dialog_title": "마커 프리셋 가져오기",
        "preset_csv_filter": "CSV 파일 (*.csv)",
        "preset_export_success": "{n}개 프리셋을 저장했습니다.",
        "preset_export_error": "저장하지 못했습니다: {err}",
        "preset_import_success": "{n}개 프리셋을 불러왔습니다.",
        "preset_import_error": "CSV 파일을 읽지 못했습니다: {err}",
        "preset_import_empty": "가져올 수 있는 프리셋이 CSV 안에 없습니다.",
        # GelView / ProfileView / StdCurveView
        "canvas_empty_hint": "이미지를 열거나  Ctrl+V 로 붙여넣으세요\n(드래그 앤 드롭도 됩니다)",
        "profile_title": "밀도 프로파일 (검출 영상 기준)",
        "profile_disclosure": "레인 프로필",
        "profile_disclosure_tip": "레인 신호 그래프를 펼치거나 접습니다. 분석값은 바뀌지 않습니다.",
        "group_band_advanced": "고급 검출 설정",
        "group_overlay_display": "표시 옵션",
        "focus_overlay": "선택한 레인만 강조",
        "focus_overlay_tip": "선택한 레인을 강조하되 모든 레인의 밴드 범위와 MW는 계속 표시합니다. 끄면 기존 레인 색상으로 표시합니다. 복사·저장 옵션은 별도입니다.",
        "profile_empty_hint": "밴드 분석을 실행하면 레인별 곡선이 표시됩니다",
        "std_curve_empty_hint": "BSA 표준 레인 2개 이상에서 표준곡선이 생성됩니다",
        # 메뉴바 (예전엔 툴바였음 — 항목이 늘면서 카테고리별 메뉴로 재구성)
        "menu_file": "파일",
        "menu_new_window": "새 창",
        "menu_close_window": "창 닫기",
        "menu_new_window_tip": "완전히 빈 새 창을 하나 더 엽니다.",
        "menu_recent_files": "최근 파일",
        "menu_recent_empty": "(최근 파일 없음)",
        "menu_recent_clear": "목록 지우기",
        "recent_file_missing_title": "파일을 찾을 수 없음",
        "recent_file_missing_msg": "이 파일을 더 이상 찾을 수 없습니다(이동되었거나 삭제됨):\n{path}",
        "menu_western": "웨스턴블롯",
        "menu_western_open": "만들기",
        "menu_edit": "편집",
        "menu_info": "정보",
        "menu_language": "언어",
        "lang_name_ko": "한국어",
        "lang_name_en": "English",
        "toolbar_paste": "붙여넣기",
        "toolbar_project_open": "프로젝트 열기",
        "toolbar_project_save": "프로젝트 저장",
        "toolbar_project_save_tip": "현재 이미지와 모든 조정·레인·분석 상태를 .bandwagon 파일 하나로 저장합니다.\n이미 저장/열어둔 파일이 있으면 그 자리에 바로 덮어씁니다. (Ctrl+S)",
        "toolbar_composite_studio": "합성 (Western Blot)",
        "toolbar_composite_studio_tip": "가시광+UV 사진을 정렬해 합성하는 별도 창을 엽니다.\n이미 만들어둔 .bwcomposite 파일을 여는 것도 이 창 안에서 할 수 있습니다.",
        "toolbar_composite_import": "기존 합성 파일 불러오기",
        "toolbar_composite_import_tip": "이미 내보낸 .bwcomposite 파일을 열어 밴드 분석을 시작합니다.",
        "toolbar_copy_result": "결과 이미지 복사",
        "toolbar_copy_result_tip": "현재 이미지를 클립보드로 복사합니다(분석 결과 있으면 포함 여부를 물어봄).",
        "toolbar_save_result": "결과 이미지 저장",
        "toolbar_save_result_tip": "현재 이미지를 파일로 저장합니다(분석 결과 있으면 포함 여부를 물어봄).",
        "toolbar_export_csv": "CSV 내보내기",
        "toolbar_reset_all": "전체 초기화",
        "toolbar_undo": "되돌리기",
        "toolbar_undo_tip": "마지막 이미지·레인·보정·분석 설정·메모 변경을 되돌립니다 (최대 200단계, Ctrl+Z)",
        "toolbar_redo": "다시하기",
        "toolbar_redo_tip": "되돌리기를 취소하고 다시 적용합니다 (Ctrl+Y)",
        "status_nothing_to_redo": "다시 적용할 작업이 없습니다.",
        "status_redo_done": "다시하기 완료.",
        "toolbar_help": "사용법",
        "toolbar_about": "개발자 정보",
        "toolbar_privacy": "개인정보처리방침",
        "toolbar_privacy_tip": "개인정보처리방침을 기본 브라우저에서 엽니다. 외부 웹사이트에 연결됩니다.",
        "privacy_open_failed": "브라우저를 열지 못했습니다. 이 주소로 접속하세요: {url}",
        "toolbar_check_updates": "업데이트 확인...",
        "update_title": "BandWagon 업데이트",
        "update_checking": "GitHub에서 최신 버전을 확인하는 중입니다...",
        "update_check_failed": "업데이트 확인 실패",
        "update_current": "현재 v{version}이 최신 버전입니다.",
        "update_available": "BandWagon {version} 업데이트가 있습니다.",
        "update_current_version": "현재 버전",
        "update_new_version": "새 버전",
        "update_installer": "설치 파일",
        "update_package": "업데이트 파일",
        "update_size_unknown": "크기 정보 없음",
        "update_asset_pending": "등록 대기 중",
        "update_release_notes": "변경 내용",
        "update_no_notes": "변경 기록이 없습니다.",
        "update_later": "나중에",
        "update_skip_version": "이 버전 건너뛰기",
        "update_release_page": "릴리스 페이지",
        "update_download_install": "다운로드 및 설치",
        "update_no_installer": "이 릴리스에는 아직 Windows 설치 파일이 없습니다.",
        "update_no_portable": "이 릴리스에는 아직 포터블 ZIP 파일이 없습니다.",
        "update_no_msix": "이 릴리스에는 아직 서명된 MSIX 패키지가 없습니다. 릴리스 페이지에서 배포 상태를 확인하세요.",
        "update_no_checksum": "설치 파일 무결성 정보가 없어 앱에서는 자동 설치하지 않습니다.",
        "update_downloading": "업데이트 설치 파일을 다운로드하는 중입니다...",
        "update_progress": "{completed:.1f} MB / {total} · {speed:.1f} MB/s",
        "update_verified": "다운로드와 SHA-256 검증을 마쳤습니다.",
        "update_download_failed": "업데이트 다운로드 실패",
        "update_cancelling": "다운로드를 취소하는 중입니다...",
        "update_install_title": "업데이트 설치",
        "update_install_prompt": "BandWagon을 종료하고 업데이트 설치를 시작할까요?",
        "update_ready_later": "업데이트가 준비되었습니다. 나중에 다시 업데이트를 확인해 설치할 수 있습니다.",
        "update_launch_failed": "업데이트 실행 실패",
        "zoom_out": "축소",
        "zoom_in": "확대",
        "zoom_reset_tip": "화면에 맞춤으로 되돌리기",
        # 언어 전환 / 정보
        "lang_switch_title": "언어 변경",
        "lang_switch_restart_msg": "언어 설정이 변경되었습니다.\n프로그램을 다시 시작하면 적용됩니다.",
        "about_title": "{app} 정보",
        "about_version": "버전 v{version}   ·   릴리스 {date}",
        "about_version_qa": "버전 v{version}",
        "about_author": "제작자: 신상규 with Claude\nGitHub: https://github.com/loselessss/BandWagon",
        "about_license_notice": "오픈소스 라이브러리 사용 — 자세한 라이선스 고지는 '사용법' 창 맨 아래를 참고하세요.",
        "zoom_hint": "마우스 휠로 확대/축소 · 드래그(좌클릭/휠버튼)로 이동",
        "chk_show_overlay": "분석 오버레이 표시",
        "chk_show_overlay_tip": "레인 박스·밴드 위치선·MW 값을 화면에서만 켜고 끕니다.\n저장/복사 시에는 그때 다시 묻습니다.",
        "chk_show_guides": "가이드 표시",
        "memory_edit_failed": "메모리가 부족해 보정을 취소하고 이전 작업을 유지했습니다. 다른 이미지 창을 닫은 뒤 다시 시도하세요.",
        "chk_show_guides_tip": "모든 탭에서 격자와 중앙 십자선을 켜고 끕니다. 복사·저장 이미지에는 포함되지 않습니다.",
        "status_ready": "이미지를 열어 시작하세요.   정량은 항상 원본 기준으로 계산됩니다.",
        # 보정 탭
        "group_rotate_flip": "회전 / 반전",
        "rotate_left90": "왼쪽 90°",
        "rotate_right90": "오른쪽 90°",
        "flip_h": "좌우 뒤집기",
        "flip_v": "상하 뒤집기",
        "fine_rotate_label": "정밀",
        "btn_reset": "초기화",
        "fine_rotate_note": "정밀 회전은 보간이 들어가 강도값이 미세하게 바뀌고 모서리가 살짝\n잘릴 수 있습니다 (90°/180°는 무손실). 손을 떼면 그 자리에서 적용되고\n슬라이더 값은 유지됩니다 — '초기화'로 0°로 되돌릴 수 있습니다.",
        "slider_brightness": "밝기",
        "slider_contrast": "대비",
        "btn_invert_colors": "색상 반전",
        "invert_hint": "클릭하면 즉시 색상을 반전합니다. 다시 누르면 원래 색으로 돌아옵니다. Ctrl+Z로 되돌릴 수 있습니다. 원본에 직접 적용되어 밴드 검출에도 영향을 줍니다.",
        "btn_reset_curve": "커브 리셋",
        "btn_reset_adjust_all": "보정 전체 리셋",
        # 레인 탭
        "group_lane_assign": "레인 지정",
        "chk_lane_count": "레인 개수",
        "lane_sensitivity": "레인 검출 민감도",
        "lane_xrange": "가로 검출 범위 제한",
        "lane_width_scale": "전체 레인 너비 조절",
        "lane_width_preview": "현재 폭 기준 {percent}%",
        "lane_width_limited": "경계나 겹침 방지로 {count}개 레인의 확장이 제한됐습니다.",
        "lane_left": "왼쪽",
        "lane_right": "오른쪽",
        "lane_xrange_invalid": "좌우 범위를 확인하세요. 지정한 레인 개수를 나누기에는 범위가 너무 좁거나 순서가 잘못되었습니다.",
        "lane_sensitivity_hint": "높음: 약한 레인도 탐색 · 낮음: 배경 억제. 변경 후 자동 검출을 눌러 적용합니다.",
        "lane_count_hint": "젤에 로딩한 레인 개수를 입력하세요 — 자동 검출이 이 개수로 폭을 나눕니다.",
        "btn_reference_lanes": "선택 레인 폭으로 배치",
        "reference_lanes_tip": "마커를 포함한 한 레인의 전체 폭(이웃 레인과의 간격 포함)을 지정하고 선택하세요. 선택한 레인 위치와 폭을 유지하며 같은 폭으로 전체 레인을 배치합니다. 선택이 없으면 마커 레인을 사용합니다.",
        "reference_lanes_title": "기준 레인 배치",
        "reference_lanes_choose": "미리보기에서 기준이 될 레인을 먼저 선택하세요. 레인이 없다면 마커를 포함할 한 칸의 폭을 수동으로 지정하세요.",
        "reference_lanes_no_fit": "기준 레인의 폭과 위치로는 지정한 개수의 레인을 이미지 안에 배치할 수 없습니다. 레인 수·기준 폭·위치를 확인하세요. 기존 레인은 유지됩니다.",
        "status_reference_lanes": "기준 레인 폭 {width}px로 {n}개 배치 완료",
        "analysis_invalid_lane_spans": "레인 범위가 겹치거나 이미지 밖으로 나가 분석할 수 없습니다. 레인 조정에서 자동 검출 또는 경계 드래그로 범위를 정리하세요.",
        "btn_auto_detect_lanes": "레인 자동 검출",
        "marker_grid": "마커 기준 재배치",
        "marker_grid_choose": "기준으로 사용할 마커 레인을 선택하세요.",
        "marker_grid_invalid": "마커와 가로 범위를 확인하세요. 기존 배치를 유지했습니다.",
        "marker_grid_unchanged": "이미 마커 기준 배치와 일치합니다.",
        "tab_geometry": "기하 보정",
        "tool_rotate": "회전",
        "tool_flip": "뒤집기",
        "tool_crop": "자르기",
        "tool_warp": "펴기",
        "tool_bow": "곡률",
        "tool_shear": "기울기",
        "tool_brightness": "밝기·대비",
        "tool_curve": "톤 커브",
        "align_title": "마커 맞추기 · {name}",
        "align_action": "선택 레인 마커 맞추기",
        "align_saved": "프로젝트 마커",
        "align_choose": "이미지에서 마커 레인을 선택하세요.",
        "align_ref": "기준 kDa",
        "align_red": "빨강",
        "align_blue": "파랑",
        "align_green": "초록",
        "align_hint": "기준 밴드를 사진에서 클릭하세요. 0은 제외합니다.",
        "align_manual": "kDa를 직접 입력하거나 프리셋을 선택하세요. 0은 제외합니다.",
        "align_up": "↑ 위로",
        "align_down": "↓ 아래로",
        "align_reset": "초기화",
        "align_apply": "적용",
        "align_cancel": "취소",
        "align_invalid": "0을 제외하고 큰 값부터 순서대로 2개 이상 입력하세요.",
        "tool_repair": "사진 복원",
        "ribbon_tip_repair": "배경의 얼룩과 버블을 표시용 이미지에서만 보정합니다.",
        "repair_heal": "얼룩·작은 틈 메우기",
        "repair_clone": "복제 도장",
        "repair_bubble": "버블 제거",
        "repair_radius": "브러시 반경 ",
        "repair_hint_heal": "배경의 얼룩이나 좁은 틈을 클릭하거나 드래그하세요.",
        "repair_hint_clone": "우클릭으로 배경을 지정하고 왼쪽 버튼으로 칠하세요.",
        "repair_hint_bubble": "후보를 찾은 뒤 지울 원만 클릭하세요. 밴드와 겹치면 지우지 마세요.",
        "repair_scan": "버블 후보 찾기",
        "repair_light": "배경 밝기 균일화",
        "repair_edge": "흑백 가장자리 메우기",
        "repair_mark": "브러시 작업 영역 표시",
        "repair_compare": "누르는 동안 복원 전 보기",
        "repair_count": "복원 작업 {n}개",
        "repair_last": "마지막 복원 취소",
        "repair_clear": "복원 전체 초기화",
        "repair_note": "표시·복사·저장 이미지에만 적용됩니다. 밴드를 수정하지 마세요. 회전·자르기·펴기 등 좌표를 바꾸면 복원 내역이 초기화됩니다.",
        "repair_found": "후보 {n}개",
        "repair_apply_all": "전체 제거",
        "repair_applied": "{n}개 제거 · 검출 밴드와 겹친 후보 {skipped}개 제외",
        "repair_glare": "빛 반사 제거",
        "repair_sensitivity": "검출 민감도 ",
        "repair_scan_glare": "반사광 후보 찾기",
        "repair_hint_glare": "분홍 윤곽 안을 클릭해 배경 반사를 메웁니다. 검출 전에는 밴드를 보호할 수 없습니다.",
        "repair_overlap": "검출된 밴드와 겹쳐 복원하지 않았습니다.",
        "repair_limit": "복원 작업은 최대 500개입니다.",
        "tool_invert": "색상 반전",
        "tool_lane_adjust": "레인 조정",
        "tool_auto_lanes": "자동 검출",
        "tool_manual_lanes": "수동 조정",
        "tool_lane_list": "레인 목록",
        "tool_range": "세로 범위",
        "tool_results": "MW 결과",
        "tool_marker": "마커 설정",
        "marker_setup_hint": "밴드 개수가 다르면 대응을 확인합니다. 기준 MW 값은 마커 프리셋에서 편집하세요.",
        "marker_lane_label": "적용할 레인:",
        "marker_setup_action": "마커 지정",
        "marker_setup_no_lanes": "먼저 레인을 지정하세요.",
        "marker_setup_needs_detection": "검출 후 마커 사진에서 기준 밴드를 맞출 수 있습니다.",
        "marker_setup_detected": "검출된 밴드 {n}개 · 위에서 아래 순서로 MW를 입력하세요. 0은 제외합니다.",
        "tool_photos": "사진",
        "tool_align": "정렬",
        "tool_blend": "합성 설정",
        "tool_export": "내보내기",
        "crop_hint": "드래그로 영역을 잡고, 모서리를 각각 움직여 원근을 조정하세요. 변 손잡이는 크기 조절, 안쪽 드래그는 이동입니다. 비뚤어진 영역은 펴서 자릅니다. Enter/더블클릭: 적용 · Esc: 취소.",
        "crop_reset": "전체 영역으로",
        "trapezoid_correct": "사다리꼴",
        "trapezoid_hint": "양수: 좁은 윗변을 펼침 / 음수: 좁은 아랫변을 펼침. 값은 좁은 변의 폭 차이(%)입니다. 젤을 중앙에 맞춰 자른 뒤 조절하세요. 미리보기는 즉시 반영되며 Ctrl+Z로 되돌립니다.",
        "mw_extrapolate": "마커 범위 밖 MW 외삽 허용",
        "mw_extrapolate_tip": "기본은 꺼짐: 마커 범위 밖은 —(계산 범위 밖)로 표시합니다. 켜면 끝 두 마커의 log(MW) 기울기로 추정합니다. 외삽값은 신뢰도가 낮습니다.",
        "manual_perspective": "수동 원근 보조 자르기",
        "status_lane_overlap": "다른 레인과 겹치는 영역에는 레인을 추가할 수 없습니다. 빈 영역을 선택하거나 기존 경계를 조절하세요.",
        "crop_select": "자르기 영역 지정",
        "crop_apply": "자르기 적용",
        "ribbon_more_left": "이전 도구",
        "ribbon_more_right": "다음 도구",
        "ribbon_file_hint": "열기·저장·복사 도구를 선택하세요. 현재 설정과 미리보기는 유지됩니다.",
        "tab_color": "색상 보정",
        "section_geometry": "기하 보정 (회전·펴기·곡률·자르기)",
        "section_color": "색감 보정 (밝기·대비·반전·커브)",
        "btn_manual_lane_on": "레인 수동 조정: 켜짐",
        "btn_manual_lane_off": "레인 수동 조정: 꺼짐",
        "lane_manual_hint": "자동 검출이 빗나가면 이미지 위에서 좌우로 드래그해 직접 지정",
        "btn_clear_all_lanes": "레인 전체 삭제",
        "btn_manage_marker_presets": "마커 프리셋 관리",
        "tool_marker_presets": "마커 프리셋",
        "marker_preset_btn_tip": "자주 쓰는 단백질 마커(밴드별 분자량)를 등록/삭제합니다.\n레인 유형에서 마커를 선택하면 오른쪽 패널에서 프리셋을 사용할 수 있습니다.",
        "group_vrange": "세로 분석 범위",
        "vrange_intro": "분석할 세로(이동거리) 구간을 지정합니다. 웰이나 염료 전선(dye front)처럼 정량에서 빼고 싶은 위/아래 구간을 제외할 때 씁니다.",
        "btn_vrange_mode_off": "범위 지정: 꺼짐",
        "btn_vrange_mode_on": "범위 지정: 켜짐",
        "vrange_drag_hint": "이미지 위에서 위→아래로 드래그해 범위를 지정하세요. 이미 그려진 줄을 다시 잡으면 그 줄만 따로 미세조정할 수 있습니다.",
        "btn_reset_vrange": "범위 초기화",
        "vrange_label_full": "범위: 전체 ({h}px)",
        "vrange_label_set": "범위: {top}px ~ {bot}px (전체 {h}px 중 {pct}%)",
        "group_band_detect": "검출 설정",
        "sensitivity_tip": "값이 클수록 더 약한 밴드까지 잡아냅니다(더 민감해짐).",
        "label_sensitivity": "민감도 (높을수록 약한 밴드 포함)",
        "label_min_band_spacing": "밴드 최소간격(px)",
        "label_band_threshold": "경계 임계값",
        "band_threshold_tip": "밴드 경계(=정량 적분 범위)를 정합니다.\n값이 클수록 피크에 더 가깝게 끊어 경계가 좁아지고,\n작을수록 옆 밴드 쪽으로 더 넓게 잡힙니다.\n밴드가 촘촘해 영역이 서로 겹쳐 보이면 값을 올려보세요.",
        "label_smear_thresh": "최대 밴드 길이",
        "smear_thresh_tip": "밴드 경계 폭(위~아래 길이, px)이 이 값을 넘는 피크는\nsmear(폭 넓게 퍼진 신호)로 보아 결과(표/정량값/MW 계산)에서\n통째로 뺍니다. 0(기본값)이면 끔 — 정상 밴드 폭보다 한참 넓게\n잡아야 진짜 밴드가 같이 잘리지 않습니다.",
        "label_band_display": "밴드 표시 방식",
        "band_style_area": "영역 (경계 박스)",
        "band_style_line": "선 (피크 위치)",
        "btn_run_analysis": "밴드 검출",
        "reanalyze": "다시 분석",
        "add_band": "밴드 추가",
        "move_band": "이동",
        "drag_move_band": "밴드를 잡고 같은 레인 안에서 위아래로 이동하세요. Esc: 취소",
        "exclude_band": "제외",
        "spots": "얼룩 억제 (검출만)",
        "drag_band": "레인 안에서 밴드 위부터 아래까지 드래그하세요.",
        "pick_band": "제외할 밴드를 클릭하세요. Esc: 취소",
        "band_needs_overlay": "밴드를 이동하거나 제외하려면 분석 오버레이 표시를 켜세요.",
        "invalid_band": "분석 범위 안에서 다른 수동 밴드와 겹치지 않게 지정하세요.",
        "marker_sequence": "위에서 아래 순서로 kDa를 입력하세요. 쉼표로 구분하고 건너뛸 위치는 0으로 표시하세요.",
        "marker_invalid_sequence": "0~10000 사이의 숫자를 입력하세요. 양수인 기준값이 두 개 이상 필요합니다.",
        "marker_mismatch_names": "마커 개수 불일치: {names} · 레인 목록에서 마커를 다시 선택하세요.",
        "ribbon_detect_tip": "2번에서 정한 각 레인 범위에서 밴드를 추출합니다. 이름·타입을 확인한 뒤 실행하세요. 검출 조건이나 레인 범위를 바꾸면 다시 실행합니다.",
        "lane_col_name": "이름",
        "lane_col_type": "유형",
        "lane_col_order_delete": "순서/삭제",
        "tab_lanes": "레인",
        # 분석 탭
        "analysis_tab_note": "화면용 밝기·대비·톤 커브는 정량값을 바꾸지 않습니다.\n레인을 누르면 샘플 행으로, 밴드를 누르면 강도 칸으로 이동합니다.\n재검출은 레인·밴드 확인 → 레인 조정 아래쪽에서 실행하세요.",
        "mw_regression_placeholder": "MW 계산 대기 · 마커 한 레인에 유효한 기준점 2개 이상을 입력하세요.",
        "col_lane": "레인",
        "result_col_sample": "샘플",
        "result_sample_tip": "이 밴드가 속한 레인의 이름입니다.",
        "result_band_tip": "레인 위쪽부터 매긴 밴드 번호입니다.",
        "result_mw_tip": "마커 기준으로 추정한 분자량입니다. 단위: kDa.",
        "result_mw_missing_tip": "유효한 MW 결과가 없습니다. 마커 기준점과 밴드 대응을 확인하세요.",
        "result_cell_tip": "클릭하면 미리보기에서 해당 밴드를 강조합니다.",
        "ribbon_tip_open": "이미지 또는 저장한 프로젝트를 엽니다.",
        "ribbon_tip_new": "현재 작업을 유지하고 별도의 작업 창을 엽니다.",
        "ribbon_tip_recent": "최근 열거나 저장한 파일 목록에서 작업을 다시 엽니다.",
        "ribbon_tip_paste": "클립보드의 이미지를 가져와 새 작업을 시작합니다.",
        "ribbon_tip_location": "현재 프로젝트가 저장된 폴더를 엽니다.",
        "ribbon_tip_csv": "샘플·밴드·MW·강도·Volume 결과를 CSV 파일로 내보냅니다.",
        "ribbon_tip_memo": "프로젝트와 함께 저장할 실험 메모를 편집합니다.",
        "ribbon_tip_rotate": "90도·정밀 회전과 좌우·상하 뒤집기를 설정합니다. 자르기 전에 방향을 맞추세요.",
        "ribbon_tip_flip": "이미지를 좌우 또는 상하로 뒤집습니다.",
        "ribbon_tip_crop": "젤 영역을 잘라내거나, 자동 인식·네 모서리 지정으로 원근을 펴서 자릅니다.",
        "ribbon_tip_warp": "젤의 모서리를 지정하거나 자동 인식하여 원근을 펴는 설정을 엽니다.",
        "ribbon_tip_bow": "기준선·곡률로 휘어진 밴드를 펴고 평행사변형의 좌우·상하 전단을 조정합니다.",
        "ribbon_tip_shear": "기울어진 레인의 전단 기울기를 조절합니다.",
        "ribbon_tip_brightness": "미리보기의 밝기와 대비를 조절합니다. 정량값은 바뀌지 않습니다.",
        "ribbon_tip_curve": "톤 커브로 화면의 명암을 조절합니다. 정량값은 바뀌지 않습니다.",
        "ribbon_tip_auto_lanes": "레인 경계를 자동으로 찾는 설정을 엽니다. 자동 검출 후 밴드도 분석합니다.",
        "ribbon_tip_manual_lanes": "레인 위치와 이름·타입을 지정합니다. 밴드 검출은 3번에서 실행합니다.",
        "ribbon_tip_lane_list": "레인 이름·순서·유형(일반/마커/BSA)을 편집합니다.",
        "ribbon_tip_range": "밴드 분석에 사용할 세로 범위를 지정합니다.",
        "ribbon_tip_marker": "밴드를 검출하고 범위를 확인합니다. 레인 이름도 편집할 수 있습니다.",
        "ribbon_tip_results": "샘플·밴드·MW·강도·Volume 결과를 봅니다. 미리보기 선택과 표가 연결됩니다.",
        "ribbon_tip_quant": "BSA 표준량과 밴드 Volume으로 표준곡선을 만들고 샘플량을 추정합니다.",
        "ribbon_tip_reset": "불러온 원본으로 돌아갑니다. 자르기·보정·레인·분석 등 이후 편집을 초기화합니다.",
        "ribbon_tip_help": "작업 순서와 각 기능의 사용법을 확인합니다.",
        "ribbon_tip_about": "앱 버전과 라이선스 정보를 확인합니다.",
        "ribbon_tip_update": "새 버전이 있는지 확인하고 업데이트 안내를 엽니다.",
        "ribbon_tip_language": "화면에 사용할 언어를 선택합니다.",
        "result_col_mw": "MW",
        "col_band": "밴드",
        "col_mw_kda": "MW(kDa)",
        "col_intensity": "강도",
        "col_volume": "RawIntDen",
        "tab_analysis": "분석",
        # 탭 이름
        "tab_adjust": "보정",
        "tab_warp": "펴기",
        "tab_std": "BSA 정량",
        "project_memo_label": "메모",
        "project_memo_placeholder": "이 분석에 대한 메모를 남기세요 — 프로젝트 저장 시 함께 저장됩니다.",
        # 보정 탭 마무리
        "adjust_display_only_note": "보정은 화면 표시용입니다. 분석값은 바뀌지 않습니다.",
        # 펴기 탭
        "warp_intro": "기울어지거나 구겨진 젤을 직사각형으로 폅니다. 똑바로 찍힌 젤이면 남길 영역의 네 모서리만 찍어 잘라낼 수도 있습니다(자르기 = 직사각형 펴기).\n기하 변환이라 정량값에는 영향이 거의 없습니다.",
        "btn_auto_warp": "젤 영역 자동 인식 후 자르기",
        "warp_or_manual_corners": "또는 직접 코너 지정",
        "btn_corner_mode_off": "젤 영역 지정: 꺼짐",
        "btn_corner_mode_on": "젤 영역 지정: 켜짐",
        "corner_click_order": "이미지 위에서 드래그해 사각형을 만든 뒤, 네 모서리를 끌어 맞추고 Enter를 누르거나 '변환 실행'을 클릭하세요.\n(똑바른 젤이면 그대로 자르기, 기울었으면 펴집니다)",
        "corner_count": "코너 {n}/4",
        "corner_count_auto": "코너 4/4 (자동)",
        "btn_apply_warp": "선택 영역 펴서 자르기",
        "btn_reset_corners": "코너 초기화",
        "group_region": "자르기 / 펴기",
        "group_bow_correction": "부채꼴(곡률) 보정",
        "bow_correction_info": "그래디언트 젤에서 가운데 레인이 위/아래로 처지는(부채꼴) 휨을 보정합니다.\n슬라이더를 움직이며 밴드 줄이 수평이 되는 지점을 찾으세요.",
        "label_curvature": "곡률",
        "bow_sign_hint": "양수: 가운데가 아래로 처진(웃는 모양) 경우  /  음수: 가운데가 위로 솟은 경우",
        "group_shear_correction": "평행사변형·사다리꼴 보정",
        "shear_correction_info": "전단으로 레인과 밴드를 수직·수평으로 맞춥니다. 사다리꼴은 양수로 좁은 윗변을, 음수로 좁은 아랫변을 펼칩니다.",
        "label_shear": "좌우 전단",
        "label_shear_vertical": "상하 전단",
        "shear_horizontal_hint": "위쪽이 오른쪽으로 치우쳤으면 양수, 왼쪽이면 음수로 조절합니다. 원본 픽셀 기준입니다.",
        "shear_vertical_hint": "왼쪽이 아래로 처졌으면 양수, 위로 올라갔으면 음수로 조절합니다. 원본 픽셀 기준입니다.",
        "shear_sign_hint": "미리보기에 즉시 반영됩니다. 가장자리는 반사 영상으로 채워지므로 분석에서 제외하세요. 보정 후 다시 검출해야 합니다.",
        "corner_insufficient_title": "코너 부족",
        "corner_insufficient_msg": "코너 4개가 필요합니다. 현재 {n}개.\n",
        "corner_done_msg": "코너 4개 완료 — 점을 드래그해 조정한 뒤 Enter 또는 '변환 실행'으로 적용",
        "warp_detect_fail_title": "인식 실패",
        "warp_detect_fail_msg": "젤 영역을 찾지 못했습니다.\n",
        "opencv_required_title": "OpenCV 필요",
        "opencv_required_warp_msg": "펴기 기능은 OpenCV가 필요합니다.\npip install opencv-python",
        "opencv_required_autodetect_msg": "자동 인식은 OpenCV가 필요합니다.\npip install opencv-python",
        "no_image_title": "이미지 없음",
        "no_image_msg": "먼저 이미지를 불러오세요.",
        "std_label_placeholder": "BSA 표준 레인을 지정하고 밴드 분석을 실행하세요.",
        "status_lane_added": "{name} 추가 ({x1}–{x2}px)",
        "status_lane_changed_reanalyze": "레인 위치/폭이 변경되었습니다 — 밴드 분석을 다시 실행하세요.",
        "detect_fail_title": "검출 실패",
        "detect_fail_no_signal": "레인을 구분할 만한 신호가 없습니다. 직접 드래그해 지정하세요.",
        "detect_fail_count_msg": "{n}개로 나눌 만한 신호 굴곡을 찾지 못했습니다. 직접 드래그해 지정하세요.",
        "status_auto_lane_done": "레인 자동 검출 완료 — {n}개",
        "lane_kind_sample": "일반",
        "lane_kind_marker": "마커",
        "lane_kind_bsa": "BSA",
        "lane_kind_hidden": "표시 안 함",
        "btn_delete": "삭제",
        "delete_this_lane_tip": "이 레인 삭제",
        "status_lane_reordered": "레인 순서를 변경했습니다.",
        "status_lane_deleted": "{name} 삭제됨 — 남은 레인 {n}개",
        "status_lanes_cleared": "레인을 전부 삭제했습니다.",
        "bsa_conc_title": "BSA 농도",
        "bsa_conc_label": "{name}의 BSA 양 (μg):",
        "no_bands_title": "밴드 없음",
        "no_bands_run_analysis_msg": "이 레인에서 밴드가 검출되지 않았습니다. 레인 범위와 밴드 검출 설정을 조정한 뒤 다시 마커를 선택하세요.",
        "status_presets_saved": "마커 프리셋 {n}개 저장됨.",
        "no_lanes_title": "레인 없음",
        "no_lanes_msg": "'레인' 탭에서 레인을 먼저 지정하세요.",
        "status_analysis_done": "밴드 {n}개 검출 완료 · 정량: 원본 기준",
        "status_analysis_done_smear": "밴드 {n}개 검출 완료 (smear {s}개 제외) · 정량: 원본 기준",
        "mw_interp_result": "MW 보간(PCHIP)  참고 R²(선형 기준) = {r2:.4f}   (마커 {n_markers}레인, 기준점 {n_points}개)",
        "status_mw_interp_done": "MW 보간 완료  참고 R²={r2:.4f}  (마커 {n_markers}레인)",
        "std_need_more_lanes": "BSA 표준 레인 2개 이상 + 밴드 분석이 필요합니다.",
        "std_sample_est_line": "{name}: {est:.2f} μg (BSA 환산)",
        "quant_nonpositive": "표준량이 늘어도 신호가 증가하지 않습니다. 표준량과 선택한 밴드를 확인하세요.",
        "quant_outside": "표준 범위 밖 · 정량값 미표시",
        "quant_peak_area": "Gel Analyzer 방식 · 기준선 위 피크 면적",
        "std_curve_summary": "표준곡선 ({metric})\nR² = {r2:.4f}\n단백질량(µg) = {slope:.4g}×측정값 + {icept:.3g}",
        "std_sample_est_header": "[시료 밴드의 BSA 환산 질량]",
        "crop_selected_size": "선택: {w:.0f}×{h:.0f}px",
        "crop_select_first_msg": "이미지 위에서 드래그해 자를 영역을 먼저 지정하세요.",
        "crop_too_small_title": "영역이 너무 작음",
        "crop_too_small_msg": "잘라낼 영역이 너무 작습니다. 다시 지정해 주세요.",
        "status_crop_done": "자르기 완료 — {w:.0f}×{h:.0f}px",
        "auto_detect_done_title": "자동 인식 완료",
        "auto_detect_done_msg": "젤 영역을 인식했습니다. 표시된 코너로 펴시겠습니까?\n아니요를 누르면 코너를 드래그해 조정할 수 있습니다.",
        "status_warp_done": "펴기 완료 — {w}×{h}px",
        "dlg_open_title": "열기",
        "dlg_open_filter": "모든 지원 파일 (*.png *.jpg *.jpeg *.tif *.tiff *.bmp *.webp *.bandwagon *.bwcomposite);;이미지 (*.png *.jpg *.jpeg *.tif *.tiff *.bmp *.webp);;BandWagon 프로젝트 (*.bandwagon);;웨스턴 블롯 합성 (*.bwcomposite)",
        "clipboard_source_name": "클립보드",
        "clipboard_empty_msg": "클립보드에 이미지가 없습니다.",
        "open_failed_title": "열기 실패",
        "export_image_title": "이미지 내보내기",
        "export_image_question": "어떤 이미지를 내보낼까요?",
        "export_plain": "사진만",
        "export_with_overlay": "분석 포함(합성)",
        "export_overlay_only": "오버레이만(투명 배경)",
        "export_marker_border_only": "마커 MW와 테두리만(투명 배경)",
        "export_overlay_components_title": "오버레이 구성 선택",
        "export_component_border": "테두리",
        "export_component_bands": "밴드 범위",
        "export_component_marker_mw": "Marker MW",
        "export_component_lane_mw": "레인 MW (일반·BSA)",
        "export_component_annotation": "Annotation (레인 이름)",
        "export_options_title": "복사 · 이미지 저장 옵션",
        "export_select_all": "전체 선택",
        "warp_short_hint": "네 모서리를 지정한 뒤 Enter로 원근을 보정하세요.",
        "corner_short_hint": "드래그로 사각형 만들기 → 모서리 조정 → Enter",
        "fine_rotate_short_hint": "놓으면 적용됩니다. 미세 회전은 가장자리와 정량값에 영향을 줄 수 있습니다.",
        "intensity_unit_hint": "배경을 뺀 레인 평균 강도를 밴드 높이 방향으로 적분한 값 (상대 단위).",
        "volume_unit_hint": "밴드 영역에 포함된 원본 회색조 픽셀값의 합입니다. 배경을 빼지 않습니다.",
        "export_include_photo": "사진 포함",
        "export_elements_hint": "테두리 · 밴드 범위 · MW · 레인 이름을 각각 선택합니다. 밴드 범위는 화면의 영역/피크 선 방식을 따릅니다. 밴드 범위와 레인 MW는 기본으로 꺼져 있습니다.",
        "export_text_transparency": "글자 투명도",
        "export_graphic_transparency": "그림·테두리 투명도",
        "export_link_transparency": "투명도 함께 조절",
        "export_transparency_hint": "0%: 선명하게 · 100%: 완전히 투명하게",
        "export_preview_hint": "체크무늬는 투명 영역입니다. 실제 결과는 원본 해상도로 생성됩니다.",
        "export_empty_hint": "보이는 요소가 없습니다. 항목을 선택하거나 투명도를 낮추세요.",
        "export_copy_action": "클립보드로 복사",
        "export_save_action": "이미지 저장…",
        "advanced_geometry": "곡률 · 기울기 세부 보정",
        "reset_rotation": "회전 초기화",
        "reset_bow": "곡률 초기화",
        "reference_bow_title": "곡률 펴기",
        "curve_fit": "화면에 맞춤",
        "curve_inline_hint": "보라색 점은 곡률과 이미지 보정을 조절합니다. 왼쪽 작은 ↕ 손잡이는 이미지와 보정량을 유지한 채 기준선만 위아래로 이동합니다. 휠: 확대 · 가운데 드래그: 이동 · Esc: 취소.",
        "curve_move_line": "기준선만 이동 — 이미지는 그대로 유지",
        "warp_then_curve": "펴기 후 곡률 손잡이 표시",
        "reference_bow_hint": "빨간 기준선의 점 5개를 끌면 이 화면에서 펴진 결과가 실시간으로 바뀝니다. 노란 선은 목표 수평선입니다. 원본 보기 버튼을 누르는 동안 원본을 확인할 수 있습니다. 빈 곳 클릭: 기준선 이동 · 휠: 확대 · 가운데 버튼 드래그: 이동. 적용을 눌러야 원본에 반영됩니다.",
        "reference_hold_original": "원본 보기 (누르고 있기)",
        "reference_preview": "펴진 결과 · 실시간 미리보기",
        "reference_edit": "원본 · 기준선 조정",
        "reference_reset": "기준선 초기화",
        "reference_apply": "곡률 펴기 적용",
        "reset_shear": "전단·사다리꼴 초기화",
        "mode_view_hint": "보기 · 드래그로 이동 / 휠로 확대",
        "mode_lane_hint": "레인 조정 · 드래그로 추가 / 테두리로 폭 조절 / Esc로 종료",
        "mode_corner_hint": "젤 영역 지정 · 네 꼭짓점을 맞춘 뒤 Enter로 적용 / Esc로 종료",
        "mode_vrange_hint": "분석 범위 · 위아래로 드래그 / Esc로 종료",
        "analysis_empty": "마커를 준비하고 레인·밴드 확인에서 밴드를 검출하세요.",
        "analysis_no_bands": "분석 완료 · 검출된 밴드가 없습니다. 레인 범위와 민감도를 확인하세요.",
        "analysis_stale": "분석 조건이 바뀌었습니다. 다시 분석하세요.",
        "analysis_ready": "밴드 {n}개 · 표와 이미지에서 선택할 수 있습니다.",
        "lane_move_up": "레인 위로 이동",
        "lane_move_down": "레인 아래로 이동",
        "btn_cancel": "취소",
        "nothing_to_copy_msg": "복사할 이미지가 없습니다.",
        "status_copied_to_clipboard": "결과를 클립보드에 복사했습니다.",
        "status_table_copied": "선택한 표 내용을 복사했습니다.",
        "overlay_included_suffix": " (분석 포함)",
        "nothing_to_save_msg": "저장할 이미지가 없습니다.",
        "default_filename_with_overlay": "gel_result_분석포함.png",
        "default_filename_overlay_only": "gel_result_오버레이만.png",
        "status_saved": "저장됨: {path}",
        "gelproj_filter": "BandWagon 프로젝트 (*.bandwagon)",
        "toolbar_project_save_as": "프로젝트 새로 저장",
        "toolbar_project_save_as_tip": "지금 상태를 새 파일 이름/위치로 저장합니다(사본 만들기).",
        "menu_project_open_location": "프로젝트 현재 위치 열기",
        "menu_project_open_location_tip": "지금 작업 중인 프로젝트 파일이 있는 폴더를 탐색기로 엽니다.",
        "no_project_path_msg": "아직 저장하거나 불러온 프로젝트 파일이 없습니다.",
        "unsaved_changes_title": "저장하지 않은 변경사항",
        "unsaved_changes_msg": "마지막 저장 이후 바뀐 내용이 있습니다. 저장할까요?",
        "unsaved_save_btn": "저장",
        "unsaved_discard_btn": "저장 안 함",
        "status_project_saved": "프로젝트 저장됨: {path}",
        "project_save_failed_title": "프로젝트 저장 실패",
        "version_warning_title": "버전 경고",
        "version_warning_msg": "이 프로젝트 파일은 더 최신 버전의 프로그램에서 저장되었습니다.\n일부 정보가 무시될 수 있습니다.",
        "status_project_loaded": "프로젝트 불러옴: {path}  (레인 {n}개)",
        "gelproj_invalid_msg": "올바른 .bandwagon 파일이 아닙니다(필수 항목 누락).",
        "project_open_failed_title": "프로젝트 열기 실패",
        "run_analysis_first_msg": "먼저 밴드 분석을 실행하세요.",
        "status_csv_saved": "CSV 저장됨: {path}",
        "status_reset_to_loaded": "불러온 이미지를 기준으로 모든 편집을 초기화했습니다.",
        "status_reset_done": "초기화되었습니다.",
        # 부팅 스플래시
        "splash_loading_ui": "화면을 그리는 중...",
        "opening_preview": "파일을 여는 중…",
        "home_tab": "시작",
        "home_resume": "작업으로 돌아가기",
        "recent_pin": "상단에 고정",
        "recent_unpin": "고정 해제",
        "recent_folder": "파일 위치 열기",
        "recent_remove": "목록에서 제거",
        "splash_loading_tabs": "탭 구성 중...",
        "splash_tab_adjust": "보정 도구 불러오는 중...",
        "splash_tab_warp": "펴기 도구 불러오는 중...",
        "splash_tab_lanes": "레인 도구 불러오는 중...",
        "splash_tab_analysis": "분석 도구 불러오는 중...",
        "splash_tab_std": "표준곡선 도구 불러오는 중...",
        "splash_tab_memo": "메모 탭 불러오는 중...",
        "splash_almost_done": "거의 다 됐습니다...",
        # 합성 탭
        "composite_studio_title": "웨스턴 블롯 합성 스튜디오",
        "composite_intro": "가시광 사진(마커가 보이는 일반 사진)과 UV 사진(밴드가 보이는 형광 사진)을 코너 4점으로 정렬해 합성합니다.\n합성 결과를 .bwcomposite 파일로 내보내면 바로 밴드 분석을 시작할 수 있습니다. 이미 만들어둔 파일이 있다면 아래 '기존 합성 파일 불러오기'로 바로 여세요.",
        "composite_btn_export": "합성 내보내기 (.bwcomposite)",
        "composite_export_hint": "화면용 블렌드와 분석용 UV 그레이스케일이 한 파일에 함께 저장됩니다.",
        "composite_file_filter": "BandWagon 합성 파일 (*.bwcomposite)",
        "composite_import_title": "합성 파일 불러오기",
        "composite_import_failed_title": "합성 파일 열기 실패",
        "composite_open_now_title": "지금 분석할까요?",
        "composite_open_now_msg": "방금 내보낸 합성 파일을 바로 불러와 밴드 분석을 시작할까요?",
        "status_composite_imported": "합성 불러오기 완료: {path} — 분석은 UV 신호 기준입니다.",
        "wb_group_load": "1. 사진 불러오기",
        "wb_caption_visible": "가시광",
        "wb_caption_uv": "UV",
        "wb_thumb_click_hint": "빈 썸네일을 클릭해 불러오거나 붙여넣으세요. 이미 불러온 썸네일을 클릭하면 원본을 크게 볼 수 있습니다.",
        "wb_thumb_empty": "없음",
        "wb_pick_source_title": "사진 불러오기",
        "wb_pick_source_msg": "어떻게 불러올까요?",
        "wb_pick_source_file": "파일에서 열기",
        "wb_pick_source_paste": "클립보드에서 붙여넣기",
        "wb_btn_load_visible": "가시광 사진 열기",
        "wb_btn_load_uv": "UV 사진 열기",
        "wb_group_align": "2. 정렬 (UV 코너 지정)",
        "wb_corner_hint": "UV 사진 위에서 드래그해 사각형을 만든 뒤 네 모서리를 끌어 맞추세요. 가시광 사진이 그 영역에 어떻게 겹쳐지는지 이 화면에서 바로 보입니다.",
        "wb_opacity_label": "UV 겹침 강도",
        "wb_opacity_hint": "0%는 가시광만, 100%는 UV 신호를 가장 강하게 겹칩니다. 미리보기와 내보내기에 같은 합성 설정을 사용합니다.",
        "wb_need_visible_title": "가시광 사진 필요",
        "wb_need_visible_msg": "먼저 가시광 사진을 불러오세요.",
        "wb_need_uv_corners_title": "UV 코너 필요",
        "wb_need_uv_corners_msg": "UV 사진을 불러오고 코너 4점을 지정하세요.",
        "wb_apply_failed_title": "합성 실패",
        "wb_reference_dialog_title": "가시광 원본",
        "wb_uv_reference_dialog_title": "UV 원본",
        "btn_yes": "예",
        "btn_no": "아니요",
        "status_image_info": "{w}×{h}px   밝기 {bright:+d}  대비 {contrast:+d}   |  정량은 원본 기준",
        "status_color_inverted": "색상을 반전했습니다 — 밴드 검출 결과에 영향이 있을 수 있습니다.",
        "status_fine_rotation_applied": "정밀 회전 적용 — 보간으로 강도값이 미세하게 변하고 모서리가 살짝 잘릴 수 있습니다.",
        "status_fine_rotation_reset": "정밀 회전을 초기화했습니다.",
        "status_bow_applied": "부채꼴 보정 적용 — 보간으로 강도값이 미세하게 변할 수 있습니다.",
        "status_bow_reset": "부채꼴 보정을 초기화했습니다.",
        "status_shear_applied": "기울기 보정 적용 — 보간으로 강도값이 미세하게 변할 수 있습니다.",
        "status_shear_reset": "기울기 보정을 초기화했습니다.",
        "status_nothing_to_undo": "되돌릴 작업이 없습니다.",
        "status_undo_done": "되돌리기 완료 — 남은 단계 {n}",
        "curve_io_label": "입력 {ix:>3}   출력 {iy:>3}",
        "corner_name_tl": "1 좌상",
        "corner_name_tr": "2 우상",
        "corner_name_br": "3 우하",
        "corner_name_bl": "4 좌하",
        "help_html":
            "<h3>기본 흐름</h3>"
            "<p><b>이미지 준비 → 레인 지정·마커 입력 → 밴드 검출·확인 → 결과·내보내기</b> 순서로 진행합니다. "
            "각 단계는 자유롭게 오갈 수 있고, 오른쪽 아래 다음 버튼으로도 이어갈 수 있습니다.</p>"

            "<h3>리본 구성</h3>"
            "<p><b>파일</b>(새 창·열기·최근 파일·붙여넣기·프로젝트 저장/새로 저장/현재 위치 열기·"
            "결과 이미지 내보내기·메모) 안에 <b>웨스턴블롯</b>(합성 만들기·기존 합성 파일 불러오기), "
            "<b>편집</b>(초기화·되돌리기)이 있습니다. <b>옵션</b>에서 프리셋·언어·사용법·개발자 정보·업데이트를 엽니다. "
            "저장·되돌리기·다시하기는 왼쪽 위에서 항상 사용할 수 있습니다.</p>"
            "<p>상단 아이콘을 누르면 오른쪽에 그 도구의 설정만 표시됩니다. "
            "슬라이더 조정은 즉시 반영됩니다. 자르기·기준선을 편집하다 이동하면 적용/편집 취소/이동 취소를 묻습니다.</p>"

            "<h3>이미지 불러오기 / 저장</h3>"
            "<p>"
            "· <b>파일 &gt; 열기(Ctrl+O)</b>: 그림·.bandwagon 프로젝트·.bwcomposite 합성 파일을 "
            "구분 없이 한 대화상자에서 고르면 확장자를 보고 알아서 불러옵니다. "
            "<b>지금 창은 그대로 두고 새 창을 하나 더 띄웁니다</b> — 여러 젤을 동시에 띄워두고 "
            "비교할 수 있습니다. <b>붙여넣기(Ctrl+V)</b>는 예전처럼 지금 창에 바로 적용됩니다<br>"
            "· 설치본에서는 탐색기에서 .bandwagon/.bwcomposite 파일을 더블클릭해도 바로 열립니다"
            "(아이콘 색으로 두 종류가 구분됩니다)<br>"
            "· <b>결과 이미지 복사 / 저장</b>: 사진·테두리·Marker MW·레인 이름을 체크하고 "
            "글자와 그림의 투명도를 조절합니다. 사진을 끄면 투명 오버레이만 출력합니다. "
            "CSV 저장: 밴드별 MW·강도·Volume 표 저장<br>"
            "· <b>되돌리기(Ctrl+Z)</b>: 이미지 보정뿐 아니라 레인·분석 설정·세로 범위·채널·"
            "밴드 표시 방식·메모 변경까지 최근 200단계를 작업 순서대로 취소"
            "</p>"

            "<h3>프로젝트 저장 / 불러오기 (.bandwagon)</h3>"
            "<p>"
            "· <b>프로젝트 저장(Ctrl+S)</b>: 현재 이미지 + 밝기/대비/톤커브 + 레인 구성 + 메모 + "
            "분석 파라미터를 파일 하나(.bandwagon)에 통째로 저장. 이미 열었거나 저장한 적 있는 "
            "파일이면 대화상자 없이 그 자리에 바로 덮어씁니다<br>"
            "· <b>프로젝트 새로 저장(Ctrl+Shift+S)</b>: 항상 새 이름/위치를 물어봅니다(사본 만들기)<br>"
            "· <b>프로젝트 현재 위치 열기</b>: 지금 작업 중인 프로젝트 파일이 있는 폴더를 탐색기로 엽니다<br>"
            "· 마지막 저장 이후 바뀐 내용이 있는 채로 창을 닫으려 하면 저장할지 물어봅니다<br>"
            "· 그림 파일 열기는 '파일 &gt; 열기' 하나로 통합돼 있습니다(.bandwagon 확장자면 자동으로 프로젝트로 불러옴)<br>"
            "· '결과 이미지 저장'(PNG)과는 다릅니다 — PNG는 보기용 최종 이미지 한 장이고, "
            ".bandwagon은 다시 열어 레인·커브·분석을 수정할 수 있는 작업 파일입니다."
            "</p>"

            "<h3>화면 보기</h3>"
            "<p>"
            "· 마우스 휠: 확대/축소 (커서 위치 기준)<br>"
            "· 좌클릭 드래그(기본 상태) 또는 휠버튼 드래그: 화면 이동<br>"
            "· '분석 오버레이 표시' 체크: 레인 박스·밴드선·MW 표시를 화면에서만 켜고 끄기<br>"
            "· 미리보기 상단의 '가이드 표시': 모든 탭에서 격자와 중앙 십자선 켜기·끄기"
            "</p>"

            "<h3>기하 보정 도구</h3>"
            "<p>기하 보정 도구에서는 화면에 10% 간격 격자와 빨간 "
            "중앙 십자선이 겹쳐 보여 수평/수직이 맞는지 눈으로 확인하기 "
            "쉽습니다 — 화면 전용이라 저장/내보내기 이미지에는 안 나타납니다.<br>"
            "기울어지거나 사다리꼴로 찍힌 젤을 직사각형으로 폅니다. "
            "자동 인식이 안 맞으면 코너 지정 모드를 켜고 이미지 위에서 드래그해 "
            "사각형을 만든 뒤 <b>네 모서리를 끌어</b> 맞추세요.<br>"
            "그래디언트 젤 특유의 부채꼴(가운데가 처지거나 솟는) 휨은 "
            "'부채꼴(곡률) 보정' 슬라이더로 라이브 미리보기를 보며 조정합니다.<br>"
            "사진이 평행사변형으로 비스듬히 찍혀 위/아래 변의 좌우 위치가 어긋난 경우는 "
            "'기울기(전단) 보정' 슬라이더로 바로잡습니다 — 레인 경계선이 수직이 되는 "
            "지점을 찾으면 됩니다.<br>"
            "· 이 탭을 포함해 곳곳의 슬라이더는 <b>Alt를 누른 채로 드래그</b>하면 "
            "이동량이 1/8로 줄어 미세 조정하기 쉽습니다.</p>"

            "<h3>이미지 준비</h3>"
            "<p>회전(90°/180°/정밀회전) · 좌우·상하 반전 · 자르기 · 색상 반전 · 밝기/대비.<br>"
            "밝기·대비는 화면 표시용일 뿐 분석 결과에는 영향을 주지 않습니다. "
            "기하 보정은 분석 좌표에도 반영됩니다. 자르기 설정 안에서 원근 펴기도 사용할 수 있으며, "
            "곡률 펴기는 메인 미리보기에서 보라색 점을 끌어 조절합니다. "
            "합성 파일의 UV 분석 신호는 화면 색상 반전의 영향을 받지 않습니다.</p>"

            "<h3>파일 → 웨스턴블롯 메뉴 (합성)</h3>"
            "<p>가시광 사진(마커가 보이는 일반 사진)과 UV 사진(밴드가 보이는 형광 사진)을 "
            "정렬해 하나로 합치는 기능은 메인 창과 별개인 <b>합성 스튜디오</b> 창에서 합니다.<br>"
            "· <b>만들기</b>: 합성 스튜디오를 새로 엽니다. 빈 썸네일을 클릭해 파일에서 열거나 "
            "클립보드에서 붙여넣어 두 사진을 불러오세요(이미 불러온 썸네일을 클릭하면 원본을 "
            "크게 볼 수 있습니다). 두 사진을 모두 불러왔으면 캔버스에서 <b>UV 사진 위에</b> "
            "드래그해 사각형을 만든 뒤 네 모서리를 끌어 맞추세요 — 그 즉시 가시광 사진이 그 "
            "영역에 어떻게 겹쳐지는지 실시간으로 같이 보입니다. 정렬 아이콘에서 코너를 지정하고 합성 설정의 'UV 겹침 강도' 슬라이더로 "
            "겹쳐 보이는 정도를 조절하며 정렬을 맞추다가, 맞으면 '합성 내보내기'로 "
            ".bwcomposite 파일을 저장하세요. 저장 직후 바로 분석을 시작할지 물어봅니다<br>"
            "· <b>기존 합성 파일 불러오기</b>: 이미 만들어둔 .bwcomposite를 열어 바로 분석을 "
            "시작합니다(스튜디오를 다시 열 필요 없음)<br>"
            "· .bwcomposite 파일을 '파일 &gt; 열기'나 탐색기 더블클릭으로 열면, 메인 창에서 "
            "바로 분석을 시작하면서 빈 합성 스튜디오 창도 같이 뜹니다(새로 합성을 만들거나 "
            "다른 합성 파일을 이어서 불러올 수 있게)<br>"
            "· 합성 이미지는 화면에는 가시광+UV를 섞어 보여주지만, <b>실제 밴드 분석은 UV "
            "신호만으로 계산</b>됩니다 — 가시광 사진의 마커 글자나 종이 배경이 밴드로 "
            "오검출되는 것을 막기 위함입니다. .bwcomposite는 이 화면용 합성본과 분석용 UV "
            "그레이스케일만 담고 있어, 원본 가시광/UV 사진 두 장으로 다시 코너를 맞추는 "
            "작업은 못 합니다(그러려면 처음부터 '만들기'로 새로 해야 합니다).</p>"

            "<h3>레인·밴드 확인</h3>"
            "<p>"
            "· <b>레인 자동 검출</b>: 젤에 로딩한 레인 개수를 입력해야 합니다(촬영한 사람은 "
            "이미 아는 값이라, 그 개수로 폭을 정확히 나눕니다)<br>"
            "· <b>레인 조정</b>을 고르고 이미지 위에서 좌우 드래그 = 레인 추가<br>"
            "· 레인 경계선 드래그 = 폭 조정, 레인 이름(라벨) 드래그 = 레인 통째로 이동<br>"
            "· 테이블에서 유형을 '마커'로 바꾸면 오른쪽에 마커 설정이 표시됩니다. 검출 후에는 사진에서 기준 밴드를 클릭하세요.<br>"
            "· 민감도는 <b>값이 클수록 더 약한 밴드까지</b> 검출합니다<br>"
            "· <b>경계 임계값</b>: 밴드 경계(=정량 적분 범위)를 조절합니다. 값이 클수록 "
            "피크에 더 가깝게 끊어 경계가 좁아지고, 밴드가 촘촘해 경계 영역이 서로 "
            "겹쳐 보이면 값을 올리면 해결됩니다. 정량값(강도·Volume)도 이 값에 따라 "
            "함께 바뀝니다<br>"
            "· <b>밴드 표시 방식</b>: '영역'(경계 박스, 기본)과 '선'(피크 위치 한 줄) 중 "
            "고를 수 있습니다 — 표시만 바뀌고 정량값에는 영향이 없습니다<br>"
            "· 레인 목록에서 마커 유형을 선택해 기준값을 입력하고 밴드 검출·확인에서 검출합니다."
            "</p>"

            "<h3>결과·내보내기 / 정량</h3>"
            "<p>검출된 밴드의 MW·강도·Volume 표를 보여줍니다. "
            "MW 보간과 참고 R² 회귀는 마커와 샘플의 밴드 위쪽 경계를 기준으로 계산되며, "
            "정량 계산은 항상 보정 전 원본 데이터를 사용합니다.</p>"

            "<h3>메모</h3>"
            "<p>파일 메뉴의 메모에서 여는 자유 메모장입니다. 이 분석에 대한 메모를 남기면 "
            "프로젝트 저장/불러오기 시 함께 저장·복원됩니다. 새 이미지를 열면(같은 창에서 "
            "새로 시작하면) 초기화됩니다.</p>"

            "<h3>마커 프리셋</h3>"
            "<p>자주 쓰는 마커(밴드별 분자량)를 등록해두면 다음에 같은 마커를 쓸 때 "
            "레인 목록에서 마커를 선택할 때 프리셋으로 입력합니다. 개수가 다르면 대응을 확인하세요. "
            "'내보내기…'/'가져오기…'로 CSV 파일로 백업하거나 다른 컴퓨터/동료와 공유할 수 있습니다.</p>"

            "<h3>오픈소스 라이선스 고지</h3>"
            "<p style='font-size:11px;'>"
            "{app}은 다음 오픈소스 라이브러리를 사용합니다:<br>"
            "· <b>PyQt5</b> — GPL v3 (이 프로그램 또한 소스코드를 공개하여 호환성을 유지합니다)<br>"
            "· <b>NumPy</b>, <b>SciPy</b>, <b>Pillow</b> — BSD 계열 허가형 라이선스<br>"
            "· <b>OpenCV</b> — Apache License 2.0<br>"
            "각 라이브러리는 해당 프로젝트의 저작권자에게 권리가 있으며, "
            "이 프로그램은 그 라이브러리들을 비수정 상태로 활용만 합니다."
            "</p>",
    },
    "en": {
        "ribbon_tip_western": "Create a visible/UV composite or open one for analysis. Your current work is preserved.",
        "quant_workflow_hint": "Click a band on the image and review the selection. Clicking a BSA band also suggests nearby bands in other standards.",
        "quant_lane_tip": "Choose a lane for quantification, or select it directly on the image.",
        "quant_amount_tip": "Protein amount loaded in the selected BSA lane. Use Assign to apply it.",
        "quant_assign": "Assign / apply BSA",
        "quant_assign_tip": "Use this lane as a BSA standard and recalculate with the entered amount. Undo with Ctrl+Z.",
        "quant_remove": "Change to sample",
        "quant_remove_tip": "Change the selected BSA lane back to a sample without changing marker calibration.",
        "quant_invalid_standards": "The standard curve requires distinct BSA amounts and measurements. Check the selected bands and amounts.",
        "quant_to_results": "Back to MW results →",
        "edit_result_lane": "Adjust this lane",
        "return_to_results": "Back to results →",
        "redetect_to_results": "Detect again and view results →",
        "quant_to_results_tip": "Keep BSA settings and return to MW results, copy and save commands.",
        "workflow_corners_incomplete": "Select all four corners before applying perspective crop, or discard the edit to continue.",
        "workflow_export_stale": "Out-of-date results were not exported. Detect bands with the changed settings before copying or saving.",
        "tool_orientation": "Rotate & flip",
        "tool_shape": "Curvature & shear",
        "workflow_options": "Settings",
        "workflow_options_tip": "Manage marker presets, language, help, author information and updates.",
        "marker_number_label": "Marker lane number (from left)",
        "marker_number_invalid": "Marker lane {n} does not exist. Choose one of the {count} detected lanes.",
        "marker_prepare_hint": "Choose a preset and marker lane number before detection. Matching band counts calculate kDa immediately; mismatches require confirmation.",
        "workflow_prepare": "Image",
        "workflow_files": "Files",
        "workflow_analysis": "Band analysis",
        "workflow_to_prepare": "Next: prepare image →",
        "workflow_to_adjust_lanes": "Next: adjust lanes →",
        "workflow_to_lane_list": "Next: name and classify lanes →",
        "result_all_lanes": "All lanes",
        "peak_integration": "Peak integration baseline",
        "peak_area_method": "Peak area method",
        "peak_area_sum": "Pixel sum (default)",
        "peak_area_trapezoid": "Trapezoidal integration",
        "peak_area_simpson": "Simpson integration",
        "peak_area_pchip": "Shape-preserving cubic (PCHIP)",
        "peak_area_gaussian": "Gaussian fit",
        "peak_area_lorentzian": "Lorentzian fit",
        "peak_area_pseudo_voigt": "Pseudo-Voigt fit",
        "peak_fit_options": "Peak fit settings",
        "peak_fit_center_shift": "Allowed centre shift",
        "peak_fit_fixed_center": "Lock detected centre",
        "peak_fit_min_width": "Minimum FWHM",
        "peak_fit_max_width": "Maximum FWHM",
        "peak_fit_auto_width": "Automatic (band span)",
        "peak_fit_min_r2": "Minimum fit R²",
        "peak_fit_loss": "Fit loss",
        "peak_fit_linear": "Least squares",
        "peak_fit_soft_l1": "Reduce impact of outliers (Soft L1)",
        "peak_fit_robust_percent": "Robust scale (% of peak height)",
        "peak_fit_mix_percent": "Lorentzian height fraction",
        "peak_fit_auto_mix": "Fit automatically",
        "peak_fit_failed": "Fit did not meet criteria · no peak area",
        "peak_fit_invalid_width": "Maximum FWHM must exceed minimum FWHM.",
        "peak_fits_failed": "{n} peaks could not be fitted",
        "peak_fit_profile": "Band {band} · green: fitted curve · R² {r2:.3f}",
        "peak_baseline_linear": "Connect endpoints (default)",
        "peak_baseline_mean": "Mean endpoint (flat)",
        "peak_baseline_minimum": "Lower endpoint (flat)",
        "export_text_size": "Text size",
        "export_preview_zoom": "Preview zoom",
        "export_save_file_action": "Save PNG/JPG…",
        "export_save_failed": "Could not save the image: {error}",
        "workflow_select_lane_hint": "Select a lane on the image to inspect its name and width.",
        "workflow_selected_lane": "Selected: {name}\nLeft {left}px · Right {right}px · Width {width}px",
        "marker_review_here": "Review marker band assignments",
        "marker_review_counts": "{name}: {detected} detected / {expected} preset bands. Adjust detection or review assignments here; no need to return to the previous step.",
        "workflow_lanes": "Define lanes",
        "workflow_marker": "Detect & review bands",
        "experimental_features": "Experimental features",
        "vertical_lane_names": "Display lane names vertically",
        "quant_pick_band": "Select the band to quantify",
        "quant_review_lane": "Lane · standard mass",
        "quant_review_status": "Status",
        "quant_review_mw": "Est. MW",
        "quant_review_status_mw": "Status · MW",
        "quant_review_signal": "Signal",
        "quant_review_est": "Est. mass",
        "quant_review_std_tag": "Std",
        "quant_result_title": "Quantitation result",
        "quant_copy_result": "Copy result",
        "quant_result_copied": "Quantitation result copied to clipboard.",
        "quant_candidate": "Review candidate",
        "quant_single_candidate": "One candidate · unconfirmed",
        "quant_confirmed": "Confirmed",
        "quant_no_band": "No band detected",
        "quant_confirm": "Confirm",
        "quant_cancel_review": "Cancel",
        "quant_review_pending": "Confirm the dashed candidates before calculating.",
        "quant_two_levels": "Two standard mass levels cannot validate linearity.",
        "quant_review_details": "{status} · Lane width {width} px",
        "quant_review_region": "Integration Y {top}–{bottom} px",
        "quant_profile_hint": "Band {band} · dashed: baseline / shaded: peak area",
        "quant_unrecorded": "Not recorded",
        "quant_mass": "Loaded mass",
        "quant_sample_inputs": "Sample inputs",
        "quant_sample_load": "Load (µL)",
        "quant_sample_dilution": "Dilution (stock = 1)",
        "quant_sample_group": "Stock group",
        "quant_group_hint": "Same name for samples from one stock",
        "quant_save_sample": "Apply inputs",
        "quant_invalid_dilution": "Enter a dilution factor of 1 or more, or leave it unrecorded.",
        "quant_stock_conc": "Stock equivalent {conc:.3g} mg/mL (BSA basis)",
        "quant_dilution_spread": "{group}: {count} valid dilutions, {low:.3g}–{high:.3g} mg/mL (max/min {ratio:.2f}×)",
        "quant_missing_standard": "Quantitation paused: {lanes}. Detect and select a band in each listed lane, or remove its BSA standard assignment.",
        "quant_bsa_pending": "BSA concentration and volume needed: {lanes}. Select each lane, enter both values, then press 'Assign / apply BSA'.",
        "quant_bsa_unentered": "Enter concentration and volume",
        "quant_bsa_enter_hint": "Enter the concentration (mg/mL) and volume (µL) for each lane marked BSA, then press 'Assign / apply BSA'. Applying moves to the next lane that still needs values.",
        "marker_kind_hint": "Marker values saved. They will be linked on detection.",
        "bsa_kind_hint": "Marked as a BSA lane. Enter its concentration and volume in step 3, BSA quantitation.",
        "marker_candidate": "Sensitivity {value}: {count} peaks match the preset count. Verify their positions.",
        "workflow_results": "Results & export",
        "workflow_file_tip": "Open files, save projects, edit notes, use Western blot tools, or access app settings.",
        "workflow_back": "← Back",
        "workflow_crop_hint": "Drag around the gel. Enter applies the crop; Esc cancels it.",
        "workflow_define_hint": "Set the lane count and run automatic detection. Then drag a boundary to adjust its width.",
        "workflow_redetect_here": "Settings changed. Run band detection again here.",
        "workflow_back_tip": "Return to the previous step without losing your work.",
        "workflow_to_lanes": "Next: define lanes →",
        "workflow_to_marker": "Next: detect & review bands →",
        "workflow_to_results": "Next: view results →",
        "workflow_empty_hint": "Open or paste an image to start. Saved projects can be opened too.",
        "workflow_prepare_hint": "Set orientation, crop the gel, then correct curvature and shear. Adjustments appear immediately and can be undone with Ctrl+Z.",
        "workflow_lanes_hint": "Set positions and widths, then name and type lanes. Selecting Marker opens its settings.",
        "workflow_marker_hint": "Shift+drag: add band · Right-click or select and press Delete: exclude · Ctrl+Z: undo",
        "workflow_results_hint": "Select a lane or band on the image to find its result. Choose exported layers in the copy options.",
        "workflow_detect_hint": "Define lanes and detect bands. You can freely visit any step using the top navigation.",
        "workflow_stale_hint": "The image, lanes, or detection settings changed. Return to lanes & bands and run detection again.",
        "workflow_pending_title": "Unapplied preview",
        "workflow_pending_text": "The crop, perspective corners or reference-line edit has not been applied. What would you like to do before continuing?",
        "workflow_apply_continue": "Apply and continue",
        "workflow_discard_continue": "Discard and continue",
        "wb_bright_bands": "UV: bright bands on a dark background",
        "wb_bright_bands_hint": "Check for bright UV bands; uncheck for dark bands on white. This selects the signal for blending; analysis is normalized to dark bands.",
        "autosave_failed": "Autosave failed. Please save your work with Ctrl+S.",
        "recovery_title": "Recover unsaved work",
        "recovery_question": "{source}\nAn autosaved session from {time} is available. Recover it?\nYes: recover / No: delete copy / Cancel: decide next time",
        "recovery_window_title": "Recovered work (save required)",
        # MarkerDialog
        "marker_dialog_title": "Enter Marker MW (kDa)",
        "preset_label": "Preset:",
        "preset_manual_entry": "Manual entry",
        "preset_manage_btn": "Manage…",
        "marker_hint_default": "{n} band(s) detected. Enter molecular weight (kDa) top to bottom.",
        "marker_hint_matched": "Applied '{name}' — {n} band(s) matched and filled in automatically. You can still edit the values.",
        "marker_hint_mismatch": "'{name}' has {preset_n} band(s), but {n} were detected. Please match each detected band to a preset value.",
        "preset_match_row_label": "  Band {n} match:",
        # MarkerPresetManager
        "preset_manager_title": "Manage Marker Presets",
        "preset_col_name": "Name",
        "preset_col_bands": "Bands (kDa, high->low)",
        "preset_add_btn": "Add…",
        "preset_remove_btn": "Remove Selected",
        "preset_add_title": "Add Preset",
        "preset_add_name_label": "Preset name:",
        "preset_add_mw_label": "Enter molecular weights from highest to lowest, comma-separated (e.g. 250,130,95,70,55,35,25,15):",
        "input_error_title": "Input Error",
        "preset_mw_parse_error": "Please enter numbers separated by commas.",
        "preset_export_btn": "Export…",
        "preset_import_btn": "Import…",
        "preset_export_dialog_title": "Export Marker Presets",
        "preset_import_dialog_title": "Import Marker Presets",
        "preset_csv_filter": "CSV Files (*.csv)",
        "preset_export_success": "Saved {n} preset(s).",
        "preset_export_error": "Could not save the file: {err}",
        "preset_import_success": "Imported {n} preset(s).",
        "preset_import_error": "Could not read the CSV file: {err}",
        "preset_import_empty": "No presets found in that CSV.",
        # GelView / ProfileView / StdCurveView
        "canvas_empty_hint": "Open an image or paste with Ctrl+V\n(drag & drop also works)",
        "profile_title": "Density Profile (detection image)",
        "profile_disclosure": "Lane profile",
        "profile_disclosure_tip": "Expand or collapse lane signal graphs without changing analysis values.",
        "group_band_advanced": "Advanced settings",
        "group_overlay_display": "Display options",
        "focus_overlay": "Highlight selected lane only",
        "focus_overlay_tip": "Highlight the selected lane while keeping every lane's band ranges and MW visible. Turn off for original lane colours. Copy and save options stay independent.",
        "profile_empty_hint": "Run band analysis to see per-lane curves here",
        "std_curve_empty_hint": "A standard curve appears once 2+ BSA standard lanes are analyzed",
        # Menu bar (used to be a toolbar -- reorganized into category menus as it grew)
        "menu_file": "File",
        "menu_new_window": "New Window",
        "menu_close_window": "Close Window",
        "menu_new_window_tip": "Open another completely blank window.",
        "menu_recent_files": "Recent Files",
        "menu_recent_empty": "(No recent files)",
        "menu_recent_clear": "Clear List",
        "recent_file_missing_title": "File Not Found",
        "recent_file_missing_msg": "This file could no longer be found (it may have been moved or deleted):\n{path}",
        "menu_western": "Western Blot",
        "menu_western_open": "Create",
        "menu_edit": "Edit",
        "menu_info": "Info",
        "menu_language": "Language",
        "lang_name_ko": "한국어",
        "lang_name_en": "English",
        "toolbar_paste": "Paste",
        "toolbar_project_open": "Open Project",
        "toolbar_project_save": "Save Project",
        "toolbar_project_save_tip": "Save the current image plus all adjustments, lanes, and analysis state into one .bandwagon file.\nIf a file is already open/saved, this overwrites it in place. (Ctrl+S)",
        "toolbar_composite_studio": "Composite (Western Blot)",
        "toolbar_composite_studio_tip": "Open a separate window to align and blend a visible-light + UV photo.\nOpening a .bwcomposite file you already made is also done from inside that window.",
        "toolbar_composite_import": "Load Existing Composite File",
        "toolbar_composite_import_tip": "Open a .bwcomposite file you already exported and start band analysis.",
        "toolbar_copy_result": "Copy Result Image",
        "toolbar_copy_result_tip": "Copy the current image to the clipboard (asks whether to include analysis overlay, if any).",
        "toolbar_save_result": "Save Result Image",
        "toolbar_save_result_tip": "Save the current image to a file (asks whether to include analysis overlay, if any).",
        "toolbar_export_csv": "Export CSV",
        "toolbar_reset_all": "Reset All",
        "toolbar_undo": "Undo",
        "toolbar_undo_tip": "Undo the last image, lane, adjustment, analysis-setting, or memo change (up to 200 steps, Ctrl+Z)",
        "toolbar_redo": "Redo",
        "toolbar_redo_tip": "Cancel the undo and reapply it (Ctrl+Y)",
        "status_nothing_to_redo": "Nothing to redo.",
        "status_redo_done": "Redo complete.",
        "toolbar_help": "Help",
        "toolbar_about": "Developer Info",
        "toolbar_privacy": "Privacy Policy",
        "toolbar_privacy_tip": "Open the privacy policy in your default browser. This connects to an external website.",
        "privacy_open_failed": "Could not open the browser. Visit: {url}",
        "toolbar_check_updates": "Check for Updates...",
        "update_title": "BandWagon Update",
        "update_checking": "Checking GitHub for the latest version...",
        "update_check_failed": "Update Check Failed",
        "update_current": "You are running the latest version, v{version}.",
        "update_available": "BandWagon {version} is available.",
        "update_current_version": "Current version",
        "update_new_version": "New version",
        "update_installer": "Installer",
        "update_package": "Update package",
        "update_size_unknown": "Size unknown",
        "update_asset_pending": "Not uploaded yet",
        "update_release_notes": "Release notes",
        "update_no_notes": "No release notes are available.",
        "update_later": "Later",
        "update_skip_version": "Skip this version",
        "update_release_page": "Release page",
        "update_download_install": "Download and Install",
        "update_no_installer": "This release does not yet include a Windows installer.",
        "update_no_portable": "This release does not yet include a portable ZIP package.",
        "update_no_msix": "This release does not yet include a signed MSIX package. Check the release page for availability.",
        "update_no_checksum": "The installer has no integrity digest, so the app will not install it automatically.",
        "update_downloading": "Downloading the update installer...",
        "update_progress": "{completed:.1f} MB / {total} · {speed:.1f} MB/s",
        "update_verified": "Download and SHA-256 verification completed.",
        "update_download_failed": "Update Download Failed",
        "update_cancelling": "Cancelling the download...",
        "update_install_title": "Install Update",
        "update_install_prompt": "Quit BandWagon and start the update installer?",
        "update_ready_later": "The update is ready. Check for updates again later to install it.",
        "update_launch_failed": "Update Launch Failed",
        "zoom_out": "Out",
        "zoom_in": "In",
        "zoom_reset_tip": "Reset to fit screen",
        # Language switch / About
        "lang_switch_title": "Language Changed",
        "lang_switch_restart_msg": "The language setting has changed.\nRestart the program for it to take effect.",
        "about_title": "About {app}",
        "about_version": "Version v{version}   ·   Released {date}",
        "about_version_qa": "Version v{version}",
        "about_author": "Author: Sangkyu Shin with Claude\nGitHub: https://github.com/loselessss/BandWagon",
        "about_license_notice": "Uses open-source libraries — see the bottom of the 'Help' window for full license notices.",
        "zoom_hint": "Mouse wheel to zoom · drag (left-click or middle button) to pan",
        "chk_show_overlay": "Show analysis overlay",
        "chk_show_overlay_tip": "Toggles lane boxes/band lines/MW labels on screen only.\nYou'll be asked again when saving/copying.",
        "chk_show_guides": "Show guides",
        "memory_edit_failed": "Not enough memory. The edit was cancelled and the previous work was retained. Close other image windows and try again.",
        "chk_show_guides_tip": "Toggle the grid and center crosshair on any tab. Guides are not copied or saved.",
        "status_ready": "Open an image to get started.   Quantification is always computed from the raw image.",
        # Adjust tab
        "group_rotate_flip": "Rotate / Flip",
        "rotate_left90": "Rotate Left 90°",
        "rotate_right90": "Rotate Right 90°",
        "flip_h": "Flip Horizontal",
        "flip_v": "Flip Vertical",
        "fine_rotate_label": "Fine",
        "btn_reset": "Reset",
        "fine_rotate_note": "Fine rotation uses interpolation, so intensity values shift slightly and\ncorners may be slightly cropped (90°/180° are lossless). Releasing the\nslider applies it immediately and the value is kept — use 'Reset' to\nreturn to 0°.",
        "slider_brightness": "Brightness",
        "slider_contrast": "Contrast",
        "btn_invert_colors": "Invert Colors",
        "invert_hint": "Click to invert colors immediately. Click again to restore the original colors. Undo with Ctrl+Z. Applied to the original image, affecting band detection too.",
        "btn_reset_curve": "Reset Curve",
        "btn_reset_adjust_all": "Reset All Adjustments",
        # Lanes tab
        "group_lane_assign": "Lane Assignment",
        "chk_lane_count": "Lane count",
        "lane_sensitivity": "Lane sensitivity",
        "lane_xrange": "Limit horizontal detection range",
        "lane_width_scale": "Adjust all lane widths",
        "lane_width_preview": "{percent}% of current widths",
        "lane_width_limited": "{count} lanes limited by image edges or neighbours.",
        "lane_left": "Left",
        "lane_right": "Right",
        "lane_xrange_invalid": "Check the left/right bounds. The range is reversed or too narrow for the requested lane count.",
        "lane_sensitivity_hint": "Higher: retain faint lanes. Lower: suppress background. Apply by running auto-detect again.",
        "lane_count_hint": "Enter the number of lanes you loaded on the gel — auto-detect splits the width by this count.",
        "btn_reference_lanes": "Repeat selected lane width",
        "reference_lanes_tip": "Draw and select a full lane interval around the marker, including inter-lane spacing. Repeat this width while keeping the reference fixed. If nothing is selected, use the marker lane.",
        "reference_lanes_title": "Reference lane layout",
        "reference_lanes_choose": "Select a reference lane in the preview first. If there are no lanes, manually draw one full lane interval around the marker.",
        "reference_lanes_no_fit": "The requested lanes cannot fit within the image at this reference width and position. Check the lane count, width, and position. Existing lanes are kept.",
        "status_reference_lanes": "Placed {n} lanes at the reference width of {width}px",
        "analysis_invalid_lane_spans": "Lane ranges overlap or extend outside the image. Use automatic detection or drag lane boundaries in Lane adjustment before analyzing.",
        "btn_auto_detect_lanes": "Auto-Detect Lanes",
        "marker_grid": "Align lanes to marker",
        "marker_grid_choose": "Select a marker lane as the reference.",
        "marker_grid_invalid": "Check the marker and horizontal range. Existing lanes were kept.",
        "marker_grid_unchanged": "Lanes already match the marker layout.",
        "tab_geometry": "Geometry",
        "tool_rotate": "Rotate",
        "tool_flip": "Flip",
        "tool_crop": "Crop",
        "tool_warp": "Straighten",
        "tool_bow": "Curvature",
        "tool_shear": "Shear",
        "tool_brightness": "Brightness",
        "tool_curve": "Tone curve",
        "align_title": "Align marker · {name}",
        "align_action": "Align selected marker",
        "align_saved": "Project marker",
        "align_choose": "Select a marker lane on the image.",
        "align_ref": "Anchor kDa",
        "align_red": "Red",
        "align_blue": "Blue",
        "align_green": "Green",
        "align_hint": "Click the reference band on the image. Zero skips a band.",
        "align_manual": "Enter kDa or choose a preset. Zero skips a band.",
        "align_up": "↑ Up",
        "align_down": "↓ Down",
        "align_reset": "Reset",
        "align_apply": "Apply",
        "align_cancel": "Cancel",
        "align_invalid": "Enter at least two descending values. Zero skips a band.",
        "tool_repair": "Retouch",
        "ribbon_tip_repair": "Retouch the displayed image without changing measurements.",
        "repair_heal": "Heal spots and gaps",
        "repair_clone": "Clone stamp",
        "repair_bubble": "Bubble removal",
        "repair_radius": "Radius ",
        "repair_hint_heal": "Click or drag over a spot or narrow gap in the background.",
        "repair_hint_clone": "Right-click a background source, then paint with the left button.",
        "repair_hint_bubble": "Find candidates and click only background bubbles. Avoid bands.",
        "repair_scan": "Find bubbles",
        "repair_light": "Even out lighting",
        "repair_edge": "Fill black / white edges",
        "repair_mark": "Show brush strokes",
        "repair_compare": "Hold to see before",
        "repair_count": "Edits: {n}",
        "repair_last": "Remove last edit",
        "repair_clear": "Clear all retouching",
        "repair_note": "Display and export only. Do not edit bands. Geometry changes such as rotation or crop reset retouching.",
        "repair_found": "Candidates: {n}",
        "repair_apply_all": "Remove all",
        "repair_applied": "Removed: {n} · Skipped due to band overlap: {skipped}",
        "repair_glare": "Remove glare",
        "repair_sensitivity": "Sensitivity ",
        "repair_scan_glare": "Find glare",
        "repair_hint_glare": "Click inside a pink outline to fill background glare. Only detected bands are protected.",
        "repair_overlap": "Not applied: overlaps a detected band.",
        "repair_limit": "Maximum 500 edits.",
        "tool_invert": "Invert",
        "tool_lane_adjust": "Lane setup",
        "tool_auto_lanes": "Auto detect",
        "tool_manual_lanes": "Manual",
        "tool_lane_list": "Lane list",
        "tool_range": "Range",
        "tool_results": "MW Results",
        "tool_marker": "Marker setup",
        "marker_setup_hint": "If band counts differ, confirm assignments. Edit reference MW values in Marker presets.",
        "marker_lane_label": "Apply to lane:",
        "marker_setup_action": "Set marker",
        "marker_setup_no_lanes": "Assign lanes first.",
        "marker_setup_needs_detection": "Detect bands before aligning the reference on the image.",
        "marker_setup_detected": "{n} detected bands · Enter MW from top to bottom. Zero excludes a band.",
        "tool_photos": "Photos",
        "tool_align": "Align",
        "tool_blend": "Blend",
        "tool_export": "Export",
        "crop_hint": "Drag to select an area. Move individual corners to adjust perspective, edges to resize, or the inside to move. Skewed areas are straightened when cropped. Enter/double-click: apply; Esc: cancel.",
        "crop_reset": "Reset to full image",
        "trapezoid_correct": "Trapezoid",
        "trapezoid_hint": "Positive: expand a narrow top / negative: expand a narrow bottom. Value is the narrower edge's width difference (%). Crop and center the gel first. Live preview; Ctrl+Z undoes the correction.",
        "mw_extrapolate": "Allow MW extrapolation beyond markers",
        "mw_extrapolate_tip": "Off by default: out-of-range values show —. When enabled, estimates use the nearest two markers' log(MW) slope. Extrapolated values are less reliable.",
        "manual_perspective": "Manual perspective-assisted crop",
        "status_lane_overlap": "Cannot add a lane overlapping another lane. Select an empty region or adjust existing boundaries.",
        "crop_select": "Select crop area",
        "crop_apply": "Apply crop",
        "ribbon_more_left": "Previous tools",
        "ribbon_more_right": "Next tools",
        "ribbon_file_hint": "Choose an open, save or copy command. Current settings and preview are retained.",
        "tab_color": "Color",
        "section_geometry": "Geometry (rotate, straighten, curvature, crop)",
        "section_color": "Color (brightness, contrast, invert, curve)",
        "btn_manual_lane_on": "Manual Lane Mode: On",
        "btn_manual_lane_off": "Manual Lane Mode: Off",
        "lane_manual_hint": "If auto-detection misses, drag left-right on the image to add lanes manually",
        "btn_clear_all_lanes": "Clear All Lanes",
        "btn_manage_marker_presets": "Manage Marker Presets",
        "tool_marker_presets": "Marker Presets",
        "marker_preset_btn_tip": "Add/remove frequently-used protein markers (molecular weight per band).\nSelect Marker as a lane type to use presets in the marker panel.",
        "group_vrange": "Vertical Analysis Range",
        "vrange_intro": "Restrict band detection to a vertical (migration-distance) window — e.g. to exclude the wells or the dye front from quantification.",
        "btn_vrange_mode_off": "Range Mode: Off",
        "btn_vrange_mode_on": "Range Mode: On",
        "vrange_drag_hint": "Drag top-to-bottom on the image to set the range. Grab an existing line again to fine-tune just that one.",
        "btn_reset_vrange": "Reset Range",
        "vrange_label_full": "Range: Full ({h}px)",
        "vrange_label_set": "Range: {top}px - {bot}px ({pct}% of {h}px)",
        "group_band_detect": "Detection settings",
        "sensitivity_tip": "Higher values detect even weaker bands (more sensitive).",
        "label_sensitivity": "Sensitivity (higher includes fainter bands)",
        "label_min_band_spacing": "Min. band spacing (px)",
        "label_band_threshold": "Boundary Threshold",
        "band_threshold_tip": "Sets the band boundary (= quantification integration range).\nHigher values cut closer to the peak (narrower boundary);\nlower values extend further toward neighboring bands.\nIf bands are crowded and areas overlap visually, try raising this.",
        "label_smear_thresh": "Max Band Length",
        "smear_thresh_tip": "Any peak whose boundary width (top-to-bottom length, px) exceeds\nthis value is treated as smear (a broadly spread signal) and removed\nentirely from the results (table/quantification/MW calculation).\n0 (default) disables this — set it well above a normal band's width\nso real bands aren't cut along with the smear.",
        "label_band_display": "Band Display Style",
        "band_style_area": "Area (boundary box)",
        "band_style_line": "Line (peak position)",
        "btn_run_analysis": "Detect bands",
        "reanalyze": "Reanalyze",
        "add_band": "Add band",
        "move_band": "Move",
        "drag_move_band": "Drag a band up or down within its lane. Esc cancels.",
        "exclude_band": "Exclude",
        "spots": "Suppress spots (detection only)",
        "drag_band": "Drag from top to bottom of a band within the lane.",
        "pick_band": "Click a band to exclude it. Esc cancels.",
        "band_needs_overlay": "Show the analysis overlay to move or exclude bands.",
        "invalid_band": "Stay within the analysis range and avoid other manual bands.",
        "marker_sequence": "Enter kDa from top to bottom, separated by commas. Use 0 to skip a position.",
        "marker_invalid_sequence": "Enter values from 0 to 10000 with at least two positive references.",
        "marker_mismatch_names": "Marker count mismatch: {names}. Reselect Marker in the lane list.",
        "ribbon_detect_tip": "Extract bands from the lanes defined in step two. Check names and types before detecting. Run again after changing detection settings or lane boundaries.",
        "lane_col_name": "Name",
        "lane_col_type": "Type",
        "lane_col_order_delete": "Order/Delete",
        "tab_lanes": "Lanes",
        # Analysis tab
        "analysis_tab_note": "Display brightness, contrast and tone curves do not change quantification.\nClick a lane for its sample row, or a band for its intensity.\nDetect again at the bottom of Check lanes & bands → Lane adjustment.",
        "mw_regression_placeholder": "MW pending · Enter at least two valid reference points in one marker lane.",
        "col_lane": "Lane",
        "result_col_sample": "Sample",
        "result_sample_tip": "The name of the lane containing this band.",
        "result_band_tip": "Band number, counted from the top of the lane.",
        "result_mw_tip": "Molecular weight estimated from the marker reference, in kDa.",
        "result_mw_missing_tip": "No valid MW result. Check the marker reference points and band assignments.",
        "result_cell_tip": "Click to highlight this band in the preview.",
        "ribbon_tip_open": "Open an image or a saved project.",
        "ribbon_tip_new": "Keep this work open and start a separate workspace window.",
        "ribbon_tip_recent": "Reopen a recently opened or saved file.",
        "ribbon_tip_paste": "Start a new image workspace from the clipboard.",
        "ribbon_tip_location": "Open the folder containing the current project.",
        "ribbon_tip_csv": "Export sample, band, MW, intensity, and Volume results to CSV.",
        "ribbon_tip_memo": "Edit experiment notes saved with the project.",
        "ribbon_tip_rotate": "Set quarter-turn/fine rotation and horizontal/vertical flips. Orient the image before cropping.",
        "ribbon_tip_flip": "Flip the image horizontally or vertically.",
        "ribbon_tip_crop": "Crop the gel region or straighten and crop its perspective using automatic detection or four corners.",
        "ribbon_tip_warp": "Open perspective correction using manually selected or detected gel corners.",
        "ribbon_tip_bow": "Flatten curved bands and correct parallelograms with horizontal and vertical shear.",
        "ribbon_tip_shear": "Adjust shear to straighten slanted lanes.",
        "ribbon_tip_brightness": "Adjust preview brightness and contrast without changing quantitative values.",
        "ribbon_tip_curve": "Adjust display tones with a curve without changing quantitative values.",
        "ribbon_tip_auto_lanes": "Open automatic lane boundary detection. Detecting lanes also analyzes bands.",
        "ribbon_tip_manual_lanes": "Define lane positions, names and types here. Detect bands in step three.",
        "ribbon_tip_lane_list": "Edit lane names, order, and types (sample/marker/BSA).",
        "ribbon_tip_range": "Set the vertical range used for band analysis.",
        "ribbon_tip_marker": "Detect bands, review their boundaries, and edit lane names.",
        "ribbon_tip_results": "View sample, band, MW, intensity, and Volume results, linked to preview selections.",
        "ribbon_tip_quant": "Build a standard curve from BSA amounts and band Volume to estimate sample amounts.",
        "ribbon_tip_reset": "Return to the loaded original and reset subsequent edits, including cropping, adjustments, lanes, and analysis.",
        "ribbon_tip_help": "Read the workflow and instructions for each feature.",
        "ribbon_tip_about": "View the app version and license information.",
        "ribbon_tip_update": "Check for a new version and open update guidance.",
        "ribbon_tip_language": "Choose the display language.",
        "result_col_mw": "MW",
        "col_band": "Band",
        "col_mw_kda": "MW (kDa)",
        "col_intensity": "Intensity",
        "col_volume": "RawIntDen",
        "tab_analysis": "Analysis",
        # Tab names
        "tab_adjust": "Adjust",
        "tab_warp": "Warp",
        "tab_std": "BSA quantitation",
        "project_memo_label": "Notes",
        "project_memo_placeholder": "Leave notes about this analysis — saved together with the project.",
        # Adjust tab wrap-up
        "adjust_display_only_note": "Adjustments are for on-screen display only. Analysis values are unaffected.",
        # Warp tab
        "warp_intro": "Straighten a tilted or skewed gel into a rectangle. For an already-straight gel, just place the 4 corners of the area you want to keep to crop it (cropping = warping a rectangle).\nThis is a geometric transform, so it barely affects quantification.",
        "btn_auto_warp": "Auto-Detect Gel Area & Crop",
        "warp_or_manual_corners": "Or set corners manually",
        "btn_corner_mode_off": "Gel Area Mode: Off",
        "btn_corner_mode_on": "Gel Area Mode: On",
        "corner_click_order": "Drag a rectangle on the image, then drag the 4 corners to fit and press Enter or click 'Apply Warp'.\n(A straight gel is simply cropped; a tilted one is straightened.)",
        "corner_count": "Corners {n}/4",
        "corner_count_auto": "Corners 4/4 (auto)",
        "btn_apply_warp": "Straighten and crop selection",
        "btn_reset_corners": "Reset Corners",
        "group_region": "Crop / Warp",
        "group_bow_correction": "Bow (Curvature) Correction",
        "bow_correction_info": "Corrects the bow where the center lane sags up/down on gradient gels.\nMove the slider until the band rows look horizontal.",
        "label_curvature": "Bow",
        "bow_sign_hint": "Positive: center sags downward (smile shape)  /  Negative: center rises upward",
        "group_shear_correction": "Shear / Trapezoid Correction",
        "shear_correction_info": "Shear straightens lanes and levels bands. Trapezoid: positive expands a narrow top; negative expands a narrow bottom.",
        "label_shear": "Horizontal",
        "label_shear_vertical": "Vertical",
        "shear_horizontal_hint": "Positive for a top edge shifted right; negative for left. Values are original-image pixels.",
        "shear_vertical_hint": "Positive when the left side sags; negative when it rises. Values are original-image pixels.",
        "shear_sign_hint": "Updates the preview immediately. Reflected edge pixels must be excluded from analysis. Detect bands again after correction.",
        "corner_insufficient_title": "Not Enough Corners",
        "corner_insufficient_msg": "4 corners are required. Currently have {n}.\n",
        "corner_done_msg": "4 corners set — drag points to adjust, then press Enter or click 'Apply Warp' to apply",
        "warp_detect_fail_title": "Detection Failed",
        "warp_detect_fail_msg": "Couldn't find the gel area.\n",
        "opencv_required_title": "OpenCV Required",
        "opencv_required_warp_msg": "Warp requires OpenCV.\npip install opencv-python",
        "opencv_required_autodetect_msg": "Auto-detection requires OpenCV.\npip install opencv-python",
        "no_image_title": "No Image",
        "no_image_msg": "Please open an image first.",
        "std_label_placeholder": "Assign BSA standard lanes and run band analysis.",
        "status_lane_added": "Added {name} ({x1}–{x2}px)",
        "status_lane_changed_reanalyze": "Lane position/width changed — please run band analysis again.",
        "detect_fail_title": "Detection Failed",
        "detect_fail_no_signal": "No clear signal to separate lanes. Please drag to assign lanes manually.",
        "detect_fail_count_msg": "Couldn't find enough signal dips to split into {n} lanes. Please drag to assign lanes manually.",
        "status_auto_lane_done": "Auto lane detection complete — {n} lane(s)",
        "lane_kind_sample": "Sample",
        "lane_kind_marker": "Marker",
        "lane_kind_bsa": "BSA",
        "lane_kind_hidden": "Hide lane",
        "btn_delete": "Delete",
        "delete_this_lane_tip": "Delete this lane",
        "status_lane_reordered": "Lane order changed.",
        "status_lane_deleted": "Deleted {name} — {n} lane(s) remaining",
        "status_lanes_cleared": "All lanes cleared.",
        "bsa_conc_title": "BSA Concentration",
        "bsa_conc_label": "BSA amount for {name} (μg):",
        "no_bands_title": "No Bands",
        "no_bands_run_analysis_msg": "No bands were detected in this lane. Adjust the lane range and band detection settings, then select Marker again.",
        "status_presets_saved": "Saved {n} marker preset(s).",
        "no_lanes_title": "No Lanes",
        "no_lanes_msg": "Please assign lanes in the 'Lanes' tab first.",
        "status_analysis_done": "{n} band(s) detected · Quantitation: source pixels",
        "status_analysis_done_smear": "{n} band(s) detected ({s} smear excluded) · Quantitation: source pixels",
        "mw_interp_result": "MW interpolation (PCHIP)  ref. R² (linear) = {r2:.4f}   ({n_markers} marker lane(s), {n_points} reference point(s))",
        "status_mw_interp_done": "MW interpolation done  ref. R²={r2:.4f}  ({n_markers} marker lane(s))",
        "std_need_more_lanes": "Need 2+ BSA standard lanes plus band analysis.",
        "quant_nonpositive": "Signal does not increase with standard mass. Check the amounts and selected bands.",
        "quant_outside": "Outside calibration range · mass not reported",
        "std_sample_est_line": "{name}: {est:.2f} μg (BSA equivalent)",
        "quant_peak_area": "Gel Analyzer style · peak area above baseline",
        "std_curve_summary": "Standard curve ({metric})\nR² = {r2:.4f}\nProtein mass (µg) = {slope:.4g}×measurement + {icept:.3g}",
        "std_sample_est_header": "[BSA-equivalent mass per sample band]",
        "crop_selected_size": "Selected: {w:.0f}×{h:.0f}px",
        "crop_select_first_msg": "Please drag on the image to select an area to crop first.",
        "crop_too_small_title": "Selection Too Small",
        "crop_too_small_msg": "The selected area is too small. Please select again.",
        "status_crop_done": "Crop complete — {w:.0f}×{h:.0f}px",
        "auto_detect_done_title": "Auto-Detection Complete",
        "auto_detect_done_msg": "Detected the gel area. Warp using the shown corners?\nChoose No to drag the corners and adjust them first.",
        "status_warp_done": "Warp complete — {w}×{h}px",
        "dlg_open_title": "Open",
        "dlg_open_filter": "All Supported Files (*.png *.jpg *.jpeg *.tif *.tiff *.bmp *.webp *.bandwagon *.bwcomposite);;Images (*.png *.jpg *.jpeg *.tif *.tiff *.bmp *.webp);;BandWagon Project (*.bandwagon);;Western Blot Composite (*.bwcomposite)",
        "clipboard_source_name": "Clipboard",
        "clipboard_empty_msg": "No image found on the clipboard.",
        "open_failed_title": "Failed to Open",
        "export_image_title": "Export Image",
        "export_image_question": "Which image would you like to export?",
        "export_plain": "Image Only",
        "export_with_overlay": "With Analysis Overlay",
        "export_overlay_only": "Overlay Only (transparent)",
        "export_marker_border_only": "Marker MW and Borders Only (transparent)",
        "export_overlay_components_title": "Choose Overlay Components",
        "export_component_border": "Borders",
        "export_component_bands": "Band ranges",
        "export_component_marker_mw": "Marker MW",
        "export_component_lane_mw": "Lane MW (sample / BSA)",
        "export_component_annotation": "Annotation (lane names)",
        "export_options_title": "Copy / Save Image Options",
        "warp_short_hint": "Mark four corners and press Enter to correct perspective.",
        "corner_short_hint": "Drag a rectangle → adjust corners → Enter",
        "fine_rotate_short_hint": "Release to apply. Fine rotation may affect edges and quantification.",
        "intensity_unit_hint": "Background-subtracted mean lane intensity integrated over band height (relative units).",
        "volume_unit_hint": "Sum of original grayscale pixel values in the band region, without background subtraction.",
        "export_include_photo": "Include photo",
        "export_elements_hint": "Choose borders, bands, MW and lane names independently. Bands follow the on-screen area/peak-line style. Bands and lane MW are off by default.",
        "export_text_transparency": "Text transparency",
        "export_graphic_transparency": "Image / border transparency",
        "export_link_transparency": "Adjust transparency together",
        "export_transparency_hint": "0%: opaque · 100%: fully transparent",
        "export_preview_hint": "Checkerboard indicates transparency. Export uses the original resolution.",
        "export_empty_hint": "Nothing is visible. Select an element or reduce transparency.",
        "export_select_all": "Select All",
        "export_copy_action": "Copy to Clipboard",
        "export_save_action": "Save Image…",
        "advanced_geometry": "Advanced: curvature / shear",
        "reset_rotation": "Reset rotation",
        "reset_bow": "Reset curvature",
        "reference_bow_title": "Straighten curvature",
        "curve_fit": "Fit to view",
        "curve_inline_hint": "Purple points adjust the curve and image correction. The small left grip moves only the reference line, keeping the image and correction unchanged. Wheel: zoom; middle-drag: pan; Esc: cancel.",
        "curve_move_line": "Move reference line only — keep image unchanged",
        "warp_then_curve": "Show curve handles after straightening",
        "reference_bow_hint": "Drag the five red control points to update the straightened image live in this view. Yellow marks the target horizontal line. Hold Show original to compare. Click empty space to move the line; wheel to zoom; middle-drag to pan. The original changes only when you apply.",
        "reference_hold_original": "Show original (hold)",
        "reference_preview": "Straightened · live preview",
        "reference_edit": "Original · edit reference",
        "reference_reset": "Reset reference line",
        "reference_apply": "Apply straightening",
        "reset_shear": "Reset shear / trapezoid",
        "mode_view_hint": "View · Drag to pan / Wheel to zoom",
        "mode_lane_hint": "Lanes · Drag to add / Drag borders to resize / Esc to finish",
        "mode_corner_hint": "Gel region · Adjust four corners, then Enter to apply / Esc to finish",
        "mode_vrange_hint": "Analysis range · Drag vertically / Esc to finish",
        "analysis_empty": "Prepare a marker and detect bands in Check lanes & bands.",
        "analysis_no_bands": "Analysis complete · No bands detected. Check lane ranges and sensitivity.",
        "analysis_stale": "Analysis settings changed. Run analysis again.",
        "analysis_ready": "{n} bands · Select in the table or image.",
        "lane_move_up": "Move lane up",
        "lane_move_down": "Move lane down",
        "btn_cancel": "Cancel",
        "nothing_to_copy_msg": "No image to copy.",
        "status_copied_to_clipboard": "Result copied to clipboard.",
        "status_table_copied": "Copied selected cells.",
        "overlay_included_suffix": " (with overlay)",
        "nothing_to_save_msg": "No image to save.",
        "default_filename_with_overlay": "gel_result_with_overlay.png",
        "default_filename_overlay_only": "gel_result_overlay_only.png",
        "status_saved": "Saved: {path}",
        "gelproj_filter": "BandWagon Project (*.bandwagon)",
        "toolbar_project_save_as": "Save Project As",
        "toolbar_project_save_as_tip": "Save the current state to a new file name/location (make a copy).",
        "menu_project_open_location": "Open Project Location",
        "menu_project_open_location_tip": "Open the folder containing the current project file in Explorer/Finder.",
        "no_project_path_msg": "No project file has been saved or opened yet.",
        "unsaved_changes_title": "Unsaved Changes",
        "unsaved_changes_msg": "There are changes since the last save. Save them?",
        "unsaved_save_btn": "Save",
        "unsaved_discard_btn": "Don't Save",
        "status_project_saved": "Project saved: {path}",
        "project_save_failed_title": "Failed to Save Project",
        "version_warning_title": "Version Warning",
        "version_warning_msg": "This project file was saved by a newer version of the program.\nSome information may be ignored.",
        "status_project_loaded": "Project loaded: {path}  ({n} lane(s))",
        "gelproj_invalid_msg": "Not a valid .bandwagon file (missing required entries).",
        "project_open_failed_title": "Failed to Open Project",
        "run_analysis_first_msg": "Please run band analysis first.",
        "status_csv_saved": "CSV saved: {path}",
        "status_reset_to_loaded": "Reset all edits back to the originally loaded image.",
        "status_reset_done": "Reset complete.",
        # Boot splash
        "splash_loading_ui": "Drawing the screen...",
        "opening_preview": "Opening file…",
        "home_tab": "Home",
        "home_resume": "Resume editing",
        "recent_pin": "Pin to top",
        "recent_unpin": "Unpin",
        "recent_folder": "Open containing folder",
        "recent_remove": "Remove from list",
        "splash_loading_tabs": "Building tabs...",
        "splash_tab_adjust": "Loading adjust tools...",
        "splash_tab_warp": "Loading warp tools...",
        "splash_tab_lanes": "Loading lane tools...",
        "splash_tab_analysis": "Loading analysis tools...",
        "splash_tab_std": "Loading standard curve tools...",
        "splash_tab_memo": "Loading notes tab...",
        "splash_almost_done": "Almost done...",
        # Composite tab
        "composite_studio_title": "Western Blot Composite Studio",
        "composite_intro": "Align a visible-light photo (showing markers) with a UV photo (showing fluorescent bands) using 4 corner points, then blend them.\nExporting the result as a .bwcomposite file lets you start band analysis right away. Already have a file? Use 'Load Existing Composite File' below.",
        "composite_btn_export": "Export Composite (.bwcomposite)",
        "composite_export_hint": "The display blend and the analysis-only UV grayscale are saved together in one file.",
        "composite_file_filter": "BandWagon Composite (*.bwcomposite)",
        "composite_import_title": "Import Composite File",
        "composite_import_failed_title": "Failed to Open Composite File",
        "composite_open_now_title": "Analyze Now?",
        "composite_open_now_msg": "Open the composite file you just exported and start band analysis right away?",
        "status_composite_imported": "Composite imported: {path} — analysis is based on UV signal.",
        "wb_group_load": "1. Load Photos",
        "wb_caption_visible": "Visible",
        "wb_caption_uv": "UV",
        "wb_thumb_click_hint": "Click an empty thumbnail to load or paste a photo. Click a loaded thumbnail to view the original larger.",
        "wb_thumb_empty": "None",
        "wb_pick_source_title": "Load Photo",
        "wb_pick_source_msg": "How would you like to load it?",
        "wb_pick_source_file": "Open from File",
        "wb_pick_source_paste": "Paste from Clipboard",
        "wb_btn_load_visible": "Open Visible-Light Photo",
        "wb_btn_load_uv": "Open UV Photo",
        "wb_group_align": "2. Align (Set UV Corners)",
        "wb_corner_hint": "Drag a rectangle on the UV photo, then drag the 4 corners to fit. You'll see right here how the visible-light photo overlays that area.",
        "wb_opacity_label": "UV blend strength",
        "wb_opacity_hint": "0% shows visible light only; 100% gives the strongest UV signal overlay. Preview and export use the same blend settings.",
        "wb_need_visible_title": "Visible-Light Photo Needed",
        "wb_need_visible_msg": "Please load a visible-light photo first.",
        "wb_need_uv_corners_title": "UV Corners Needed",
        "wb_need_uv_corners_msg": "Please load a UV photo and set 4 corner points.",
        "wb_apply_failed_title": "Composite Failed",
        "wb_reference_dialog_title": "Original Visible-Light Photo",
        "wb_uv_reference_dialog_title": "Original UV Photo",
        "btn_yes": "Yes",
        "btn_no": "No",
        "status_image_info": "{w}×{h}px   brightness {bright:+d}  contrast {contrast:+d}   |  quantification uses raw image",
        "status_color_inverted": "Colors inverted — this may affect band detection results.",
        "status_fine_rotation_applied": "Fine rotation applied — interpolation slightly shifts intensity values and corners may be slightly cropped.",
        "status_fine_rotation_reset": "Fine rotation reset.",
        "status_bow_applied": "Bow correction applied — interpolation may slightly shift intensity values.",
        "status_bow_reset": "Bow correction reset.",
        "status_shear_applied": "Shear correction applied — interpolation may slightly shift intensity values.",
        "status_shear_reset": "Shear correction reset.",
        "status_nothing_to_undo": "Nothing to undo.",
        "status_undo_done": "Undo complete — {n} step(s) remaining",
        "curve_io_label": "in {ix:>3}   out {iy:>3}",
        "corner_name_tl": "1 TL",
        "corner_name_tr": "2 TR",
        "corner_name_br": "3 BR",
        "corner_name_bl": "4 BL",
        "help_html":
            "<h3>Basic Workflow</h3>"
            "<p><b>Prepare image → Set lanes and markers → Detect and review → Results &amp; export.</b> "
            "Visit steps freely, or use the next-step button below the settings.</p>"

            "<h3>Ribbon Layout</h3>"
            "<p><b>File</b> (New Window, Open, Recent Files, Paste, Save/Save As/Open Project Location, "
            "Export Result Image, Notes) also contains <b>Western Blot</b> (Create/load composite), "
            "<b>Edit</b> (Reset All, Undo, Redo). <b>Options</b> contains presets, language, help, author details and updates. "
            "Save, Undo and Redo stay visible at the top left.</p>"
            "<p>Select an icon to show only that tool's settings beside the main preview. "
            "Slider adjustments appear immediately. Leaving a crop/reference-line edit asks whether to apply, discard, or keep editing.</p>"

            "<h3>Opening / Saving Images</h3>"
            "<p>"
            "· <b>File &gt; Open (Ctrl+O)</b>: pick an image, a .bandwagon project, or a .bwcomposite "
            "file in one dialog — the file extension decides which one loads. "
            "<b>This always opens in a new window</b>, leaving the current one untouched, so you can "
            "keep several gels open side by side. <b>Paste (Ctrl+V)</b> still applies to the current "
            "window as before<br>"
            "· In the installed app, double-clicking a .bandwagon or .bwcomposite file in Explorer "
            "opens it directly (the two file types have differently-colored icons)<br>"
            "· <b>Copy/Save Result Image</b>: select photo, borders, Marker MW, and lane names, "
            "and adjust text/image transparency. Uncheck photo for a transparent overlay. "
            "Export CSV: save a table of MW/intensity/volume per band<br>"
            "· <b>Undo (Ctrl+Z)</b>: undo up to 200 image, lane, adjustment, analysis-setting, "
            "vertical-range, channel, band-display, and memo changes in exact working order"
            "</p>"

            "<h3>Save / Open Project (.bandwagon)</h3>"
            "<p>"
            "· <b>Save Project (Ctrl+S)</b>: save the current image plus brightness/contrast/tone curve/lane setup/"
            "notes/analysis parameters into one .bandwagon file. If a file is already open or was saved before, "
            "this overwrites it in place with no dialog<br>"
            "· <b>Save Project As (Ctrl+Shift+S)</b>: always asks for a new name/location (make a copy)<br>"
            "· <b>Open Project Location</b>: opens the folder containing the current project file in Explorer<br>"
            "· If you try to close a window with changes since the last save, you'll be asked whether to save first<br>"
            "· Opening a project file is done through the same 'File &gt; Open' menu above (just pick a .bandwagon file)<br>"
            "· This differs from 'Save Result Image' (PNG) — a PNG is one final image for viewing, while "
            ".bandwagon is a working file you can reopen to edit lanes/curves/analysis again."
            "</p>"

            "<h3>Viewing the Canvas</h3>"
            "<p>"
            "· Mouse wheel: zoom in/out (centered on the cursor)<br>"
            "· Left-click drag (default) or middle-button drag: pan<br>"
            "· 'Show analysis overlay' checkbox: toggles lane boxes/band lines/MW labels on screen only<br>"
            "· 'Show guides' above the preview: toggle the grid and center crosshair on any tab."
            "</p>"

            "<h3>Geometry Tools</h3>"
            "<p>While a geometry tool is active, a grid every 10% and a red "
            "center crosshair overlay the canvas so you can visually check that "
            "things are level — this is screen-only and never appears in saved/exported images.<br>"
            "Straightens a tilted or trapezoidal gel photo into a rectangle. "
            "If auto-detection misses, turn on Corner Mode, drag a rectangle on the image, "
            "then <b>drag the 4 corners</b> to fit.<br>"
            "The bow (sag) typical of gradient gels — where the center dips or rises — can be corrected "
            "live with the 'Bow Correction' slider.<br>"
            "If the photo was shot at a slight angle (parallelogram-shaped, top and bottom edges "
            "horizontally offset), use the 'Shear Correction' slider — move it until the lane "
            "boundaries look vertical.<br>"
            "· Sliders here and elsewhere support <b>Alt+drag</b> for fine control — movement "
            "is scaled down to 1/8 speed.</p>"

            "<h3>Prepare Image</h3>"
            "<p>Rotate (90°/180°/fine) · flip horizontal/vertical · crop · invert colors · brightness/contrast.<br>"
            "Brightness/contrast are display-only and don't affect analysis results. "
            "Geometry tools also transform analysis coordinates. Perspective straightening is available within the crop settings. "
            "Drag purple curvature handles directly in the main preview. Display inversion does not change a composite's UV analysis signal.</p>"

            "<h3>File → Western Blot Menu (Composite)</h3>"
            "<p>Aligning and merging a visible-light photo (showing markers) with a UV photo "
            "(showing fluorescent bands) happens in its own <b>Composite Studio</b> window, "
            "separate from the main window.<br>"
            "· <b>Create</b>: opens a new Composite Studio. Click an empty thumbnail to load each "
            "photo, either by opening a file or pasting from the clipboard (click a thumbnail that "
            "already has a photo to view the original larger). Once both are loaded, drag a "
            "rectangle <b>on the UV photo</b> in the canvas, then drag the 4 corners to fit — the "
            "visible-light photo immediately shows overlaid on that area, live. Use the "
            "Align icon to place corners, then the 'UV blend strength' slider under Blend. Click 'Export Composite' to "
            "save a .bwcomposite file. You'll be asked whether to start analyzing it right away<br>"
            "· <b>Load Existing Composite File</b>: opens an already-exported .bwcomposite and "
            "starts analysis immediately (no need to reopen the studio)<br>"
            "· Opening a .bwcomposite via 'File &gt; Open' or an Explorer double-click starts "
            "analysis in the main window while also opening a blank Composite Studio alongside it "
            "(handy for making a new composite or loading another one)<br>"
            "· The screen shows the blended visible+UV image, but <b>actual band analysis is "
            "computed from UV signal only</b> — this prevents marker text or paper background from "
            "the visible-light photo being mistaken for bands. A .bwcomposite only stores this "
            "blended view plus the analysis-only UV grayscale, so it can't be reopened in the "
            "studio to redo the corner alignment (start over with 'Create' for that).</p>"

            "<h3>Check Lanes &amp; Bands</h3>"
            "<p>"
            "· <b>Auto-Detect Lanes</b>: you must enter the number of lanes loaded on the gel "
            "(you already know this, so it splits the width by exactly that count)<br>"
            "· Select <b>Lane adjustment</b> and drag left-right on the image to add a lane<br>"
            "· Drag a lane edge to resize it; drag a lane's name label to move the whole lane<br>"
            "· Switching a lane's type to 'Marker' opens the marker panel right away (reselecting reopens it)<br>"
            "· Higher sensitivity detects <b>even weaker bands</b><br>"
            "· <b>Boundary Threshold</b>: sets the band boundary (= quantification integration "
            "range). Higher values cut closer to the peak (narrower boundary) — raise this if "
            "boundary areas overlap visually when bands are crowded. Quantification values "
            "(intensity/volume) change along with this setting too<br>"
            "· <b>Band Display Style</b>: choose 'Area' (boundary box, default) or 'Line' (peak "
            "position only) — this only changes what's drawn, not the quantification<br>"
            "· Select Marker in the lane list to enter references, then detect bands."
            "</p>"

            "<h3>Results &amp; Export / Standard Curve</h3>"
            "<p>Shows a table of MW/intensity/volume for detected bands. "
            "MW interpolation and reference R² use upper band boundaries for markers and samples, and "
            "quantification always uses the raw image data, before any adjustments.</p>"

            "<h3>Notes</h3>"
            "<p>Open the free-form notes box using Notes in the File menu. Anything you write here "
            "is saved with the project and restored when you reopen it. Opening a new image (starting "
            "fresh in the same window) clears it.</p>"

            "<h3>Marker Presets</h3>"
            "<p>Save frequently-used markers (molecular weight per band) so you can fill them in automatically "
            "next time by selecting Marker in the lane list. Check assignments if the count differs. "
            "Use 'Export…'/'Import…' to back them up as a CSV file or share them with another computer or colleague.</p>"

            "<h3>Open-Source License Notice</h3>"
            "<p style='font-size:11px;'>"
            "{app} uses the following open-source libraries:<br>"
            "· <b>PyQt5</b> — GPL v3 (this program also publishes its source to remain compatible)<br>"
            "· <b>NumPy</b>, <b>SciPy</b>, <b>Pillow</b> — permissive BSD-family licenses<br>"
            "· <b>OpenCV</b> — Apache License 2.0<br>"
            "Each library's rights belong to its respective project; "
            "this program uses them unmodified."
            "</p>",
    },
}




def tr(key, **kwargs):
    """현재 언어(CURRENT_LANG)에 맞는 문구를 반환한다.
    동적인 부분은 .format(**kwargs)로 채운다 (예: tr("lane_deleted", name=x, count=3)).
    키가 어느 사전에도 없으면 키 자체를 그대로 보여줘서(조용히 죽지 않고)
    누락을 눈에 띄게 한다 — 이게 i18n 버그를 빨리 발견하는 가장 싼 방법이다."""
    table = STRINGS.get(CURRENT_LANG, STRINGS["en"])
    s = table.get(key)
    if s is None:
        s = STRINGS["en"].get(key, f"[[{key}]]")
    try:
        return s.format(**kwargs) if kwargs else s
    except Exception:
        return s




def set_lang(lang):
    """언어 전역을 바꾸고 디스크에도 저장한다(다음 실행부터 적용).
    분할 전 _toggle_language의 `global CURRENT_LANG` 대입을 대체한다."""
    global CURRENT_LANG
    CURRENT_LANG = lang
    save_lang_setting(lang)
