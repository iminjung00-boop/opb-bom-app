import streamlit as st
import pdfplumber
import pandas as pd
import re
import os
import io
from datetime import datetime
from openpyxl import Workbook
from openpyxl.styles import Font, Alignment, Border, Side, PatternFill
from openpyxl.utils import get_column_letter

# 1. 페이지 설정 및 버전 정의
APP_VERSION = "V 1.6.7"
LAST_UPDATE = "2026.12.09"

st.set_page_config(page_title=f"SMC OPB BOM 시스템 {APP_VERSION}", layout="wide")

def show_updates():
    st.info(f"""
    **🚀 {APP_VERSION} 단일 시트 체크시트(엑셀) 양식 적용 ({LAST_UPDATE})**
- **체크시트 단일 시트 출력**: 상단 결재란, 중요 사양 확인표(확인/판정 칸 포함), 주요 자재 체크리스트를 1개 시트에 통합 생성
- **핵심 주의사항 및 DISABLE OPB 추출 유지**: 기존 V 1.6.6의 모든 감지 및 정밀 추출 로직 보존
    """)

def build_checksheet_excel(project, unit, summary_rows, df_core_parts):
    wb = Workbook()
    ws = wb.active
    ws.title = "OPB_사양체크시트"

    # 스타일 정의
    font_title = Font(name="맑은 고딕", size=16, bold=True)
    font_sec = Font(name="맑은 고딕", size=11, bold=True)
    font_th = Font(name="맑은 고딕", size=10, bold=True, color="FFFFFF")
    font_td = Font(name="맑은 고딕", size=10)
    font_td_bold = Font(name="맑은 고딕", size=10, bold=True)

    fill_header = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
    fill_sub = PatternFill(start_color="D9E1F2", end_color="D9E1F2", fill_type="solid")
    fill_warn = PatternFill(start_color="FCE4D6", end_color="FCE4D6", fill_type="solid")

    thin = Side(style="thin", color="808080")
    border_all = Border(left=thin, right=thin, top=thin, bottom=thin)

    align_center = Alignment(horizontal="center", vertical="center", wrap_text=True)
    align_left = Alignment(horizontal="left", vertical="center", wrap_text=True)

    # 1. 타이틀 및 결재란 (1~3행)
    ws.merge_cells("A1:D2")
    ws["A1"] = "OPB 생산 사양 및 품질 체크시트"
    ws["A1"].font = font_title
    ws["A1"].alignment = align_center

    ws["E1"] = "작성"
    ws["F1"] = "검토"
    ws["G1"] = "승인"
    for col_idx in range(5, 8):
        c1 = ws.cell(row=1, column=col_idx)
        c2 = ws.cell(row=2, column=col_idx)
        c1.font = font_td_bold
        c1.fill = fill_sub
        c1.alignment = align_center
        c1.border = border_all
        c2.border = border_all

    ws.row_dimensions[1].height = 22
    ws.row_dimensions[2].height = 32

    # 2. 기본 정보 바 (4~5행)
    today_str = datetime.now().strftime("%Y-%m-%d")
    info_grid = [
        ("공사명", project, "호기번호", unit),
        ("작성일자", today_str, "검사자", "")
    ]
    for idx, (k1, v1, k2, v2) in enumerate(info_grid, start=4):
        ws.row_dimensions[idx].height = 22
        ws.cell(row=idx, column=1, value=k1).font = font_td_bold
        ws.cell(row=idx, column=1).fill = fill_sub
        ws.cell(row=idx, column=1).alignment = align_center

        ws.merge_cells(start_row=idx, start_column=2, end_row=idx, end_column=4)
        ws.cell(row=idx, column=2, value=v1).font = font_td
        ws.cell(row=idx, column=2).alignment = align_left

        ws.cell(row=idx, column=5, value=k2).font = font_td_bold
        ws.cell(row=idx, column=5).fill = fill_sub
        ws.cell(row=idx, column=5).alignment = align_center

        ws.merge_cells(start_row=idx, start_column=6, end_row=idx, end_column=7)
        ws.cell(row=idx, column=6, value=v2).font = font_td
        ws.cell(row=idx, column=6).alignment = align_center

        for c in range(1, 8):
            ws.cell(row=idx, column=c).border = border_all

    # 3. 섹션 1: 중요 사양 및 주의사항 체크리스트
    cur_row = 7
    ws.cell(row=cur_row, column=1, value="1. 중요 사양 및 생산 주의사항 확인").font = font_sec
    cur_row += 1

    headers_sec1 = ["No", "구분", "검사항목", "BOM 기준 사양", "확인", "판정", "비고 / 특이사항"]
    ws.row_dimensions[cur_row].height = 24
    for col_idx, h in enumerate(headers_sec1, start=1):
        cell = ws.cell(row=cur_row, column=col_idx, value=h)
        cell.font = font_th
        cell.fill = fill_header
        cell.alignment = align_center
        cell.border = border_all
    cur_row += 1

    for i, item in enumerate(summary_rows, start=1):
        ws.row_dimensions[cur_row].height = 22
        val_str = str(item["추출값"])
        is_warn = (item["구분"] == "주의사항" and val_str not in ["해당 없음", "미적용"])

        row_vals = [i, item["구분"], item["항목"], val_str, "□", "OK / NG", ""]
        for col_idx, val in enumerate(row_vals, start=1):
            cell = ws.cell(row=cur_row, column=col_idx, value=val)
            cell.font = font_td_bold if (is_warn and col_idx in [3, 4]) else font_td
            cell.alignment = align_left if col_idx in [3, 4, 7] else align_center
            cell.border = border_all
            if is_warn and col_idx in [2, 3, 4]:
                cell.fill = fill_warn
        cur_row += 1

    # 4. 섹션 2: 주요 자재 투입 체크리스트
    cur_row += 1
    ws.cell(row=cur_row, column=1, value="2. 주요 자재 투입 확인 (핵심 품목)").font = font_sec
    cur_row += 1

    if not df_core_parts.empty:
        # 최대 6개 컬럼까지 깔끔하게 배치 + 마지막 7열은 '실물확인'
        core_cols = list(df_core_parts.columns)[:6]
        headers_sec2 = core_cols + ["실물확인"]
        ws.row_dimensions[cur_row].height = 24
        for col_idx, h in enumerate(headers_sec2, start=1):
            cell = ws.cell(row=cur_row, column=col_idx, value=h)
            cell.font = font_th
            cell.fill = fill_header
            cell.alignment = align_center
            cell.border = border_all
        cur_row += 1

        for _, r in df_core_parts.iterrows():
            ws.row_dimensions[cur_row].height = 22
            vals = [str(r[c]) if pd.notna(r[c]) else "" for c in core_cols] + ["□"]
            for col_idx, val in enumerate(vals, start=1):
                cell = ws.cell(row=cur_row, column=col_idx, value=val)
                cell.font = font_td
                cell.alignment = align_center if col_idx in [1, len(vals)] else align_left
                cell.border = border_all
            cur_row += 1

    # 열 너비 및 인쇄 설정 (A4 가로 맞춤)
    col_widths = {1: 8, 2: 15, 3: 24, 4: 38, 5: 10, 6: 12, 7: 22}
    for col_idx, width in col_widths.items():
        ws.column_dimensions[get_column_letter(col_idx)].width = width

    ws.page_setup.orientation = ws.ORIENTATION_PORTRAIT
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


if os.path.exists("logo.png"):
    st.image("logo.png", width=150)

st.title(f"MGD OPB생산 BOM통합 시스템 {APP_VERSION}")
show_updates()

uploaded_file = st.file_uploader("분석할 BOM PDF 파일을 선택하세요", type="pdf")

if uploaded_file:
    with pdfplumber.open(uploaded_file) as pdf:
        all_text = ""
        all_tables = []
        for page in pdf.pages:
            content = page.extract_text() or ""
            all_text += content + "\n"
            table = page.extract_table()
            if table:
                all_tables.extend(table)

    # 2. 기본 정보 추출
    project = re.search(r"공사명\s*[:\s]+([^\n]+)", all_text).group(1).strip() if "공사명" in all_text else "미확인"
    unit = re.search(r"호기번호\s*[:\s]+([A-Z0-9]+)", all_text).group(1).strip() if "호기번호" in all_text else "미확인"

    # 🔍 현장 도면 지시 사항 추출
    dwg_instructions = []
    matches = re.findall(r"([^\.\n]*(?:MAIN|DIS)\s*OPB는\s*현장\s*도면\s*DWG\.\s*[0-9]+\s*참고하여\s*제작[^\.\n]*)", all_text)
    if matches:
        dwg_instructions = list(set([m.strip() for m in matches]))

    if all_tables:
        df_raw = pd.DataFrame(all_tables)
        header_idx = 0
        for i, row in df_raw.iterrows():
            if any(k in str(row.values) for k in ['BLOCK', '자재번호', '자재내역']):
                header_idx = i
                break
        
        df_raw.columns = df_raw.iloc[header_idx]
        df = df_raw.iloc[header_idx+1:].reset_index(drop=True).dropna(axis=1, how='all')
        df.columns = [str(c).replace('\n', ' ') for c in df.columns]

        # 🔍 DISABLE OPB 이미지 기반 사양 정밀 추출
        dis_info_list = []
        dis_raw_dict = {}
        dis_block = df[df.astype(str).apply(lambda x: x.str.contains('DISABLE OPB|E281A', case=False, na=False)).any(axis=1)]
        
        if not dis_block.empty:
            dis_content = "\n".join([" ".join(row.dropna().astype(str).values) for _, row in dis_block.iterrows()])
            
            box_m = re.search(r"BOX\s*[:\s]*([\d\s*xX,\.~10STOP-]+)", dis_content)
            type_m = re.search(r"(N221WG[^\s,]*)", dis_content)
            btn_m = re.search(r"(BUTTON\s*[:\s]*[^\n]+)", dis_content)
            mat_m = re.search(r"(MATERIAL\s*[:\s]*[^\n]+)", dis_content)
            
            if type_m:
                val = type_m.group(1).strip()
                dis_info_list.append(f"📌 **타입/품명**: {val}")
                dis_raw_dict["DISABLE_타입/품명"] = val
            if box_m:
                val = box_m.group(1).strip()
                dis_info_list.append(f"📏 **BOX 규격**: {val}")
                dis_raw_dict["DISABLE_BOX규격"] = val
            if btn_m:
                val = btn_m.group(1).strip()
                dis_info_list.append(f"🔘 **버튼 사양**: {val}")
                dis_raw_dict["DISABLE_버튼사양"] = val
            if mat_m:
                val = mat_m.group(1).strip()
                dis_info_list.append(f"🎨 **재질**: {val}")
                dis_raw_dict["DISABLE_재질"] = val
            if any(k in dis_content or k in all_text for k in ["장애자 마크 삭제", "장애인 마크 삭제"]):
                dis_info_list.append("⚠️ **특이사항**: 장애자 마크 삭제")
                dis_raw_dict["DISABLE_특이사항"] = "장애자 마크 삭제"
            if "하부 면취가공" in dis_content or "면취가공" in all_text:
                dis_info_list.append("🔧 **가공 옵션**: 하부 면취가공 할 것 (C0.5)")
                dis_raw_dict["DISABLE_가공옵션"] = "하부 면취가공 할 것 (C0.5)"

        # 3. 데이터 정밀 추출 로직
        total_floors_display = "미확인"
        a2000_area = re.search(r"A2000.*?TOTAL\s*FLOOR(.*?)(?=FRONT\s*STOP\s*FLOOR|HX\s*1000|C2620|$)", all_text, re.DOTALL | re.IGNORECASE)
        if a2000_area:
            total_floors_display = "TOTAL FLOOR " + re.sub(r'\s+', ' ', a2000_area.group(1).strip()).strip()

        material_info = "정보 없음"
        material_clean = "정보 없음"
        for line in all_text.split('\n'):
            if "MATERIAL" in line.upper():
                mat_match = re.search(r"MATERIAL\s*[:\s]*([가-힣\s\-0-9A-Z\(\)]+)", line, re.IGNORECASE)
                if mat_match:
                    material_clean = mat_match.group(1).strip()
                    material_info = f"* MATERIAL : {material_clean}"
                    break

        pcb_option = "정보 없음"
        pcb_row = df[df.astype(str).apply(lambda x: x.str.contains('E280A16')).any(axis=1)]
        if not pcb_row.empty:
            pcb_text = " ".join(pcb_row.values.flatten().astype(str)).replace('\n', '')
            pcb_match = re.search(r"(GT[\s,.]*MAIN.*?G/S)", pcb_text, re.IGNORECASE)
            if pcb_match: pcb_option = re.sub(r'\s+', ' ', pcb_match.group(1)).strip()

        aircon = "✅ 적용" if any(k in all_text.upper() for k in ["AIR-CON", "에어컨"]) else "❌ 미적용"
        skip_sw = "✅ 적용" if any(k in all_text.upper() for k in ["SKIP S/W", "오너스킵"]) else "❌ 미적용"

        parking_check = re.search(r"기준층\s*버튼\s*PARKING\s*SW\s*적용\s*\(([^)]+)\)", all_text)
        parking_val = parking_check.group(1) if (parking_check and parking_check.group(1) != "미적용") else "미적용"
        
        handicap_del = "삭제 필수" if any(k in all_text for k in ["장애자 마크 삭제", "장애인 마크 삭제"]) else "해당 없음"
        chamfer_val = "하부 면취가공 필수 (C0.5)" if "면취가공" in all_text else "해당 없음"
        emergency_call = "적용" if "비상통화장치" in all_text else "미적용"

        base_f = re.search(r"기준층\s*[:\s]*([0-9A-Z]+)", all_text)
        base_f_val = base_f.group(1).strip() if base_f else "미확인"

        open_d = re.search(r"열림방향(?:\(MAIN\))?\s*[:\s]*([가-힣A-Z/]+)", all_text)
        open_d_val = open_d.group(1).strip() if open_d else "미확인"

        opb_type = "정보 없음"
        type_f = re.search(r"OPB\s*([SD]\s*\d\s*\d\s*\d\s*[A-Z]?)", all_text, re.IGNORECASE)
        if type_f: opb_type = re.sub(r'\s+', '', type_f.group(1))

        b_size = re.search(r"BOX\s*[:\s]*([\d\s*xX,]{5,20})", all_text, re.IGNORECASE)
        b_size_val = b_size.group(1).strip() if b_size else "정보 없음"

        sw_d = re.search(r"S/W\s*PANEL.*?DWG\s*NO\.?\s*[:\s]*([0-9A-Z]+)", all_text, re.IGNORECASE | re.DOTALL)
        sw_d_val = sw_d.group(1) if sw_d else "정보 없음"

        indicator_match = re.search(r"INDICATOR\s*DATA\s*[:\s]*([^\n]+)", all_text, re.IGNORECASE)
        indicator_val = indicator_match.group(1).strip() if indicator_match else "정보 없음"

        target_mask = df.astype(str).apply(lambda x: x.str.contains('BUTTON|버튼|HIP|SJ21|PCB|BOARD|E280|E281|E282', case=False, na=False)).any(axis=1)
        df_core_parts = df[target_mask]

        # =====================================================================
        # 📋 [체크시트 항목 구성] 추후 성적서 사양 전달 시 이 리스트를 확장합니다.
        # =====================================================================
        summary_rows = [
            {"구분": "주의사항", "항목": "제작 지침 (도면)", "추출값": " / ".join(dwg_instructions) if dwg_instructions else "해당 없음"},
            {"구분": "주의사항", "항목": "기준층 PARKING SW", "추출값": parking_val},
            {"구분": "주의사항", "항목": "장애자 마크 삭제", "추출값": handicap_del},
            {"구분": "주의사항", "항목": "하부 면취가공", "추출값": chamfer_val},
            {"구분": "주의사항", "항목": "비상통화장치", "추출값": emergency_call},
            {"구분": "층수/방향", "항목": "전체 층수 정보", "추출값": total_floors_display},
            {"구분": "층수/방향", "항목": "기준층 위치", "추출값": base_f_val},
            {"구분": "층수/방향", "항목": "열림방향", "추출값": open_d_val},
            {"구분": "MAIN 사양", "항목": "OPB 타입", "추출값": opb_type},
            {"구분": "MAIN 사양", "항목": "표판 재질 사양", "추출값": material_clean},
            {"구분": "MAIN 사양", "항목": "BOX SIZE", "추출값": b_size_val},
            {"구분": "MAIN 사양", "항목": "S/W PANEL 도면번호", "추출값": sw_d_val},
            {"구분": "전장/옵션", "항목": "인디케이터", "추출값": indicator_val},
            {"구분": "전장/옵션", "항목": "PCB 옵션", "추출값": pcb_option},
            {"구분": "전장/옵션", "항목": "에어컨 적용", "추출값": "적용" if "✅" in aircon else "미적용"},
            {"구분": "전장/옵션", "항목": "오너스킵 적용", "추출값": "적용" if "✅" in skip_sw else "미적용"},
        ]

        if dis_raw_dict:
            for k, v in dis_raw_dict.items():
                summary_rows.append({"구분": "DISABLE OPB", "항목": k.replace("DISABLE_", ""), "추출값": v})

        excel_bytes = build_checksheet_excel(project, unit, summary_rows, df_core_parts)

        safe_project = re.sub(r'[\\/*?:"<>|]', "", project).strip()
        safe_unit = re.sub(r'[\\/*?:"<>|]', "", unit).strip()
        excel_filename = f"OPB_체크시트_{safe_project}_{safe_unit}.xlsx"

        # 상단 헤더 + 엑셀 다운로드 버튼 배치
        head_col1, head_col2 = st.columns([3, 1])
        with head_col1:
            st.header(f"📊 {project} ({unit})")
        with head_col2:
            st.write("")
            st.download_button(
                label="📋 체크시트 엑셀 다운로드 (.xlsx)",
                data=excel_bytes,
                file_name=excel_filename,
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                use_container_width=True
            )

        # 4. 화면 출력
        st.subheader("⚠️ 생산 핵심 주의사항")
        c_w1, c_w2 = st.columns(2)
        with c_w1:
            if dwg_instructions:
                for ins in dwg_instructions:
                    st.error(f"📐 **제작 지침: {ins}**")
            
            if parking_val != "미적용":
                st.error(f"🅿️ **기준층 PARKING SW 적용: {parking_val}**")
        
        with c_w2:
            if handicap_del == "삭제 필수":
                st.error("♿ **장애자 마크 삭제 필수**")
            if "면취가공" in all_text: 
                st.error("🔧 **하부 면취가공 필수 (C0.5)**")
            if emergency_call == "적용": 
                st.error("🚨 **비상통화장치 적용 현장**")

        st.divider()

        m_c1, m_c2, m_c3 = st.columns([2, 1, 1]) 
        with m_c1: 
            st.markdown(f"**🏢 전체 층수 정보 (TOTAL FLOOR)**")
            st.caption(total_floors_display) 
        with m_c2:
            st.metric("📍 기준층 위치", base_f_val)
        with m_c3:
            st.metric("🚪 열림방향", open_d_val)

        st.divider()

        r1_c1, r1_c2, r1_c3, r1_c4 = st.columns(4)
        with r1_c1:
            st.info(f"✨ **OPB 타입**\n\n{opb_type}")
        with r1_c2: 
            st.error(f"🎨 **표판 재질 사양**\n\n{material_info}") 
        with r1_c3: 
            st.info(f"📏 **BOX SIZE**\n\n{b_size_val}")
        with r1_c4: 
            st.info(f"📄 **도면 번호**\n\n{sw_d_val}")

        r2_c1, r2_c2, r2_c3, r2_c4 = st.columns(4)
        with r2_c1:
            st.info(f"📟 **인디케이터**\n\n{indicator_val}")
        with r2_c2: 
            st.warning(f"🔋 **PCB 옵션**\n\n{pcb_option}")
        with r2_c3: 
            st.success(f"❄️ **에어컨:** {aircon}")
        with r2_c4: 
            st.success(f"⏭️ **오너스킵:** {skip_sw}")

        st.divider()

        st.subheader("♿ DISABLE OPB 상세 사양")
        if dis_info_list:
            d_col1, d_col2 = st.columns(2)
            for idx, item in enumerate(dis_info_list):
                if idx % 2 == 0:
                    d_col1.warning(item)
                else:
                    d_col2.warning(item)
        else:
            st.info("ℹ️ 해당 PDF에는 DISABLE OPB 사양이 포함되어 있지 않거나 일반 표 형식입니다.")
        
        st.divider()

        st.subheader("🔘 주요 자재 투입 명세 (핵심)")
        st.table(df_core_parts)

        st.subheader("📦 전체 자재 리스트")
        st.dataframe(df, use_container_width=True, hide_index=True)
