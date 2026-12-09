import streamlit as st
import pdfplumber
import pandas as pd
import re
import os
import io

# 1. 페이지 설정 및 버전 정의
APP_VERSION = "V 1.6.6"
LAST_UPDATE = "2026.12.09"

st.set_page_config(page_title=f"SMC OPB BOM 시스템 {APP_VERSION}", layout="wide")

def show_updates():
    st.info(f"""
    **🚀 {APP_VERSION} 엑셀 변환 및 다운로드 기능 추가 ({LAST_UPDATE})**
- **엑셀(.xlsx) 다운로드 지원**: 추출된 중요 사양 및 자재 명세를 엑셀 파일로 즉시 다운로드 가능 (추후 성적서 양식 연동 대비)
- **핵심 주의사항 및 DISABLE OPB 추출 유지**: 기존 V 1.6.5의 모든 감지 및 정밀 추출 로직 보존
    """)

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
        dis_raw_dict = {}  # 엑셀 출력용 딕셔너리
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
        # (1) A2000 층수 정보
        total_floors_display = "미확인"
        a2000_area = re.search(r"A2000.*?TOTAL\s*FLOOR(.*?)(?=FRONT\s*STOP\s*FLOOR|HX\s*1000|C2620|$)", all_text, re.DOTALL | re.IGNORECASE)
        if a2000_area:
            total_floors_display = "TOTAL FLOOR " + re.sub(r'\s+', ' ', a2000_area.group(1).strip()).strip()

        # (2) MATERIAL 재질 정보
        material_info = "정보 없음"
        material_clean = "정보 없음"
        for line in all_text.split('\n'):
            if "MATERIAL" in line.upper():
                mat_match = re.search(r"MATERIAL\s*[:\s]*([가-힣\s\-0-9A-Z\(\)]+)", line, re.IGNORECASE)
                if mat_match:
                    material_clean = mat_match.group(1).strip()
                    material_info = f"* MATERIAL : {material_clean}"
                    break

        # (3) PCB 옵션 및 에어컨 적용 여부
        pcb_option = "정보 없음"
        pcb_row = df[df.astype(str).apply(lambda x: x.str.contains('E280A16')).any(axis=1)]
        if not pcb_row.empty:
            pcb_text = " ".join(pcb_row.values.flatten().astype(str)).replace('\n', '')
            pcb_match = re.search(r"(GT[\s,.]*MAIN.*?G/S)", pcb_text, re.IGNORECASE)
            if pcb_match: pcb_option = re.sub(r'\s+', ' ', pcb_match.group(1)).strip()

        aircon = "✅ 적용" if any(k in all_text.upper() for k in ["AIR-CON", "에어컨"]) else "❌ 미적용"
        skip_sw = "✅ 적용" if any(k in all_text.upper() for k in ["SKIP S/W", "오너스킵"]) else "❌ 미적용"

        # 추가 세부 변수 추출 (엑셀 및 화면 공용)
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
        # 📥 [엑셀 변환 데이터 구성] 추후 성적서 양식 지정 시 이 부분을 확장/수정합니다.
        # =====================================================================
        summary_rows = [
            {"구분": "기본정보", "항목": "공사명", "추출값": project},
            {"구분": "기본정보", "항목": "호기번호", "추출값": unit},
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

        # DISABLE OPB 사양이 있으면 엑셀 요약표에도 자동 추가
        if dis_raw_dict:
            for k, v in dis_raw_dict.items():
                summary_rows.append({"구분": "DISABLE OPB", "항목": k.replace("DISABLE_", ""), "추출값": v})

        df_summary = pd.DataFrame(summary_rows)

        # 메모리에 엑셀 파일 생성
        excel_buffer = io.BytesIO()
        with pd.ExcelWriter(excel_buffer, engine="openpyxl") as writer:
            df_summary.to_excel(writer, sheet_name="1_중요사양_요약", index=False)
            df_core_parts.to_excel(writer, sheet_name="2_주요자재_명세", index=False)
            df.to_excel(writer, sheet_name="3_전체자재_리스트", index=False)

            # 기본 열 너비 자동 조정
            for sheet_name in writer.sheets:
                ws = writer.sheets[sheet_name]
                for col in ws.columns:
                    max_len = max((len(str(cell.value)) for cell in col if cell.value is not None), default=10)
                    ws.column_dimensions[col[0].column_letter].width = min(max_len * 1.4 + 4, 60)

        # 파일명 특수문자 제거 후 구성
        safe_project = re.sub(r'[\\/*?:"<>|]', "", project).strip()
        safe_unit = re.sub(r'[\\/*?:"<>|]', "", unit).strip()
        excel_filename = f"OPB_사양확인_{safe_project}_{safe_unit}.xlsx"

        # 상단 헤더 + 엑셀 다운로드 버튼 배치
        head_col1, head_col2 = st.columns([3, 1])
        with head_col1:
            st.header(f"📊 {project} ({unit})")
        with head_col2:
            st.write("")  # 세로 높이 맞춤
            st.download_button(
                label="📥 중요사양 엑셀 다운로드 (.xlsx)",
                data=excel_buffer.getvalue(),
                file_name=excel_filename,
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                use_container_width=True
            )

        # 4. 화면 출력 (주의사항 - 장애자 마크 삭제 로직 반영)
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

        # 핵심 사양 요약
        m_c1, m_c2, m_c3 = st.columns([2, 1, 1]) 
        with m_c1: 
            st.markdown(f"**🏢 전체 층수 정보 (TOTAL FLOOR)**")
            st.caption(total_floors_display) 
        with m_c2:
            st.metric("📍 기준층 위치", base_f_val)
        with m_c3:
            st.metric("🚪 열림방향", open_d_val)

        st.divider()

        # 상세 제작 사양
        r1_c1, r1_c2, r1_c3, r1_c4 = st.columns(4)
        with r1_c1:
            st.info(f"✨ **OPB 타입**\n\n{opb_type}")
        with r1_c2: 
            st.error(f"🎨 **표판 재질 사양**\n\n{material_info}") 
        with r1_c3: 
            st.info(f"📏 **BOX SIZE**\n\n{b_size_val}")
        with r1_c4: 
            st.info(f"📄 **도면 번호**\n\n{sw_d_val}")

        # PCB/에어컨 대시보드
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

        # ♿ DISABLE OPB 상세 사양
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

        # 주요 자재 투입 명세
        st.subheader("🔘 주요 자재 투입 명세 (핵심)")
        st.table(df_core_parts)

        # 전체 자재 리스트
        st.subheader("📦 전체 자재 리스트")
        st.dataframe(df, use_container_width=True, hide_index=True)
