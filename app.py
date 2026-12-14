import json
import hashlib
import streamlit as st
import pandas as pd

VERSION = "1.0"

def legacy_app():
    import json
    import hashlib
    import streamlit as st
    import pandas as pd

    from collector import collect_news
    from filter_news import filter_news, extract_keywords
    from analyzer import analyze_news
    from perspectives import analyze_perspectives
    from config import DATA_DIR
    from weights import (
        evaluate_analysis,
        recalculate_weights,
        WEIGHT_PROFILES,
        METRICS,
        METRIC_NAMES
    )
    from integrator import integrate_analysis


    # =====================================
    # 1. 웹사이트 기본 설정
    # =====================================



    st.title("🔷 PRISM AI")
    st.subheader("AI 기반 다면적 경제 이슈 분석 플랫폼")
    st.divider()


    # =====================================
    # 2. 사이드바 설정
    # =====================================

    st.sidebar.header("분석 설정")

    company = st.sidebar.selectbox(
        "분석 대상 기업",
        ["NVIDIA (NVDA)"]
    )

    period = st.sidebar.selectbox(
        "데이터 수집 기간",
        ["최근 24시간", "최근 7일", "최근 30일"],
        index=1
    )

    period_map = {
        "최근 24시간": 1,
        "최근 7일": 7,
        "최근 30일": 30
    }

    days = period_map[period]

    top_n = st.sidebar.slider(
        "최대 AI 분석 기사 수",
        min_value=1,
        max_value=10,
        value=5
    )

    st.sidebar.info(
        "뉴스 수집과 1차 필터링은 "
        "OpenAI API 비용이 발생하지 않습니다."
    )

    st.sidebar.caption(
        "AI 분석 버튼을 누를 때만 "
        "OpenAI API를 호출합니다."
    )


    # =====================================
    # 3. 사용자 이슈 입력
    # =====================================

    issue = st.text_input(
        "분석할 이슈를 입력하세요.",
        placeholder="예: 중국 반도체 수출 규제"
    )

    col1, col2 = st.columns(2)


    # =====================================
    # 4. 뉴스 수집
    # =====================================

    with col1:
        collect_button = st.button(
            "📰 뉴스 수집 시작",
            use_container_width=True
        )

    if collect_button:

        st.session_state.pop("news_data", None)
        st.session_state.pop("analysis_result", None)
        st.session_state.pop("analysis_key", None)

        try:
            with st.spinner("엔비디아 뉴스를 수집 중입니다..."):

                df = collect_news("NVDA", days=days)

                if not df.empty:

                    timestamps = pd.to_datetime(
                        df["datetime"],
                        errors="coerce"
                    )

                    now = pd.Timestamp.now()
                    cutoff = now - pd.Timedelta(days=days)

                    df = df[
                        (timestamps >= cutoff) &
                        (timestamps <= now)
                    ].copy()

                if df.empty:
                    st.warning("수집된 뉴스가 없습니다.")

                else:

                    df.to_csv(
                        DATA_DIR / "nvda_news.csv",
                        index=False,
                        encoding="utf-8-sig"
                    )

                    st.session_state["news_data"] = df
                    st.session_state["collected_period"] = period

                    st.success(
                        f"뉴스 {len(df)}개 수집 성공!"
                    )

        except Exception as e:
            st.error(
                f"뉴스 수집 실패: {type(e).__name__}"
            )


    # =====================================
    # 5. AI 분석 버튼
    # =====================================

    with col2:
        analyze_button = st.button(
            "🔍 AI 심층 분석 시작",
            type="primary",
            use_container_width=True,
            disabled="news_data" not in st.session_state
        )


    # =====================================
    # 6. 1차 뉴스 필터링
    # =====================================

    filtered = None
    analysis_key = None

    if "news_data" in st.session_state and issue.strip():

        df = st.session_state["news_data"]

        filtered = filter_news(
            df,
            issue.strip(),
            top_n=top_n
        )

        # 동일한 기사와 이슈의 중복 분석 방지
        key_data = (
            issue.strip()
            + filtered.to_json(force_ascii=False)
        )

        analysis_key = hashlib.sha256(
            key_data.encode("utf-8")
        ).hexdigest()


    # =====================================
    # 7. AI 분석 실행
    # =====================================

    if analyze_button:

        if not issue.strip():
            st.warning("분석할 이슈를 입력해주세요.")

        elif filtered is None or filtered.empty:
            st.warning("관련된 기사가 없습니다.")

        elif (
            st.session_state.get("analysis_key")
            == analysis_key
            and "analysis_result" in st.session_state
        ):

            st.info(
                "이미 분석한 결과를 사용합니다. "
                "추가 API 비용이 발생하지 않습니다."
            )

        else:

            st.session_state.pop("analysis_result", None)
            st.session_state.pop("analysis_key", None)

            try:
                with st.spinner(
                    "AI가 기사 관련성과 내용을 분석하고 있습니다..."
                ):

                    result = analyze_news(
                        filtered,
                        issue.strip()
                    )

                    if result is not None:

                        st.session_state["analysis_result"] = result
                        st.session_state["analysis_key"] = analysis_key

                        st.success("AI 분석 완료!")

            except Exception as e:
                st.error(
                    f"AI 분석 실패: {type(e).__name__}"
                )

                st.caption(
                    "상태 코드: "
                    + str(getattr(e, "status_code", None))
                )


    # =====================================
    # 8. 수집 결과 표시
    # =====================================

    if "news_data" in st.session_state:

        df = st.session_state["news_data"]

        st.divider()
        st.header("📊 뉴스 수집 및 선별 결과")

        st.caption(
            "실제 수집 기간: "
            + st.session_state["collected_period"]
        )

        c1, c2, c3 = st.columns(3)

        c1.metric("전체 수집 뉴스", f"{len(df)}개")
        c2.metric("수집 출처", df["source"].nunique())

        c3.metric(
            "1차 선별 기사",
            f"{len(filtered)}개"
            if filtered is not None else "미실행"
        )

        with st.expander("출처별 뉴스 분포"):

            st.bar_chart(
                df["source"].value_counts()
            )

        if filtered is not None:

            st.subheader("1차 필터링 결과")

            keywords = extract_keywords(issue)

            st.write(
                "추출된 키워드:",
                ", ".join(keywords)
            )

            if filtered.empty:
                st.warning("일치하는 기사가 없습니다.")

            else:

                st.dataframe(
                    filtered[
                        [
                            "headline",
                            "source",
                            "relevance_score",
                            "matched_keywords"
                        ]
                    ],
                    hide_index=True,
                    use_container_width=True
                )

        with st.expander("전체 수집 뉴스 보기"):

            st.dataframe(
                df[
                    ["headline", "source", "datetime"]
                ],
                hide_index=True,
                use_container_width=True
            )

            st.download_button(
                "뉴스 CSV 다운로드",
                data=df.to_csv(
                    index=False
                ).encode("utf-8-sig"),
                file_name="nvda_news.csv",
                mime="text/csv"
            )


    # =====================================
    # 9. AI 분석 결과 표시
    # =====================================

    if (
        "analysis_result" in st.session_state
        and st.session_state.get("analysis_key")
        == analysis_key
    ):

        result = st.session_state["analysis_result"]

        st.divider()
        st.header("🤖 AI 이슈 분석 결과")

        st.write("분석 이슈:", result["issue"])
        st.write("이슈 유형:", result["category"])

        c1, c2, c3 = st.columns(3)

        c1.metric(
            "AI 분석 기사",
            result["analyzed_count"]
        )

        c2.metric(
            "최종 채택",
            result["accepted_count"]
        )

        c3.metric(
            "제외된 기사",
            result["rejected_count"]
        )

        tab1, tab2, tab3 = st.tabs([
            "채택된 기사",
            "제외된 기사",
            "API 사용량"
        ])


        # 채택 기사 표시
        with tab1:

            if not result["accepted_articles"]:
                st.warning("채택 기준을 충족한 기사가 없습니다.")

            for article in result["accepted_articles"]:

                with st.container(border=True):

                    st.subheader(
                        article["translated_title"]
                    )

                    st.caption(
                        article["original_title"]
                    )

                    score = article["relevance_score"]

                    st.write(
                        f"AI 관련성 점수: {score}/100"
                    )

                    st.progress(score / 100)

                    st.markdown("**한국어 핵심 요약**")

                    st.write(article["summary_ko"])

                    st.markdown("**관련성 판단 근거**")

                    st.write(article["reason"])
                                    # 정보 유형별 분석 결과
                    claims = article.get("claims", [])

                    if claims:

                        st.divider()
                        st.markdown("### 정보 유형별 분석")

                        type_names = {
                            "fact_claim": "사실 주장",
                            "opinion": "의견",
                            "forecast": "전망",
                            "inference": "추론",
                            "unverified": "미확인 정보"
                        }

                        # 정보 유형별 개수 계산
                        counts = {
                            key: 0 for key in type_names
                        }

                        for claim in claims:
                            claim_type = claim.get("type")

                            if claim_type in counts:
                                counts[claim_type] += 1

                        # 유형별 개수 표시
                        columns = st.columns(5)

                        for col, (key, name) in zip(
                            columns, type_names.items()
                        ):
                            col.metric(name, counts[key])

                        # 정보 유형별 그래프
                        chart_data = pd.Series({
                            type_names[key]: value
                            for key, value in counts.items()
                        })

                        st.bar_chart(chart_data)

                        st.markdown("### 세부 정보 분석")

                        for claim in claims:

                            claim_type = claim.get("type")

                            type_name = type_names.get(
                                claim_type, "기타"
                            )

                            with st.container(border=True):

                                st.markdown(
                                    f"**정보 유형: {type_name}**"
                                )

                                st.write(claim["content"])

                                st.write(
                                    "발언 주체:",
                                    claim["speaker"]
                                )

                                st.markdown("**원문 근거**")
                                st.code(
                                    claim["evidence"],
                                    language="text"
                                )

                                st.write(
                                    "분류 이유:",
                                    claim["reason"]
                                )

                                if claim.get("evidence_matched"):
                                    st.success("제공된 원문과 일치")
                                else:
                                    st.warning("원문 근거 확인 필요")

                                st.caption(
                                    "검증 상태: 외부 검증 전"
                                )

                        st.info(
                            "사실 주장은 객관적으로 검증 가능한 "
                            "내용을 의미하며, 검증된 사실을 "
                            "의미하지 않습니다."
                        )

                    st.caption(
                        f"출처: {article['source']} | "
                        f"게시 시간: {article['datetime']}"
                    )

                    url = article["url"]

                    if url.startswith(("https://", "http://")):
                        st.link_button(
                            "기사 원문 보기",
                            url
                        )


        # 제외 기사 표시
        with tab2:

            if not result["rejected_articles"]:
                st.info("제외된 기사가 없습니다.")

            for article in result["rejected_articles"]:

                with st.expander(
                    article["translated_title"]
                ):

                    st.write(
                        "관련성 점수:",
                        article["relevance_score"]
                    )

                    st.write(
                        "제외 이유:",
                        article["reason"]
                    )

                    st.write(
                        "요약:",
                        article["summary_ko"]
                    )


        # API 토큰 사용량 표시
        with tab3:

            usage = result.get("usage", {})

            input_tokens = usage.get("input_tokens", 0)
            output_tokens = usage.get("output_tokens", 0)

            c1, c2, c3 = st.columns(3)

            c1.metric("입력 토큰", input_tokens)
            c2.metric("출력 토큰", output_tokens)
            c3.metric(
                "전체 토큰",
                input_tokens + output_tokens
            )

            # 초기 요금 및 환율 가정
            input_price = 0.10
            output_price = 0.50
            exchange_rate = 1500

            cost_usd = (
                input_tokens * input_price
                + output_tokens * output_price
            ) / 1000000

            cost_krw = cost_usd * exchange_rate

            st.metric(
                "이번 분석 예상 비용",
                f"{cost_krw:.4f}원"
            )

            st.caption(
                "설정된 모델 단가와 환율을 기준으로 "
                "계산한 추정치입니다."
            )

        st.download_button(
            "AI 분석 결과 JSON 다운로드",
            data=json.dumps(
                result,
                ensure_ascii=False,
                indent=4
            ).encode("utf-8"),
            file_name="analysis_result.json",
            mime="application/json"
        )


    # =====================================
    # 10. 하단 안내
    # =====================================

    st.divider()

    st.caption(
        "PRISM AI v0.3 | AI News Analysis"
    )

    st.caption(
        "현재 분석은 기사 제목과 요약문을 기반으로 하며, "
        "관련성 점수는 정보의 사실 여부나 "
        "주가 상승 확률을 의미하지 않습니다."
    )
    # =====================================
    # 11. 이해관계자별 관점 분석 대시보드
    # =====================================

    st.divider()
    st.header("🌐 이해관계자별 관점 분석")

    st.caption(
        "동일한 경제 이슈를 다양한 이해관계자의 "
        "입장에서 분석합니다."
    )

    # 입장 표시 이름
    STANCE_NAMES = {
        "positive": "긍정적",
        "negative": "부정적",
        "neutral": "중립적",
        "mixed": "복합적",
        "unknown": "판단 불가"
    }

    VIEW_TYPE_NAMES = {
        "reported": "기사에서 확인된 입장",
        "inferred": "AI 추론",
        "insufficient": "정보 부족"
    }

    # 저장된 관점 분석 결과 경로
    perspective_path = DATA_DIR / "perspective_result.json"

    # 현재 기사 분석 결과 확인
    current_analysis = None

    if (
        "analysis_result" in st.session_state
        and analysis_key is not None
        and st.session_state.get("analysis_key") == analysis_key
    ):
        current_analysis = st.session_state["analysis_result"]


    # 분석 버튼 및 기존 결과 불러오기
    pcol1, pcol2 = st.columns(2)

    with pcol1:

        load_button = st.button(
            "📂 저장된 관점 분석 불러오기",
            width="stretch"
        )

    with pcol2:

        perspective_button = st.button(
            "🌐 새로운 관점 분석 시작",
            type="primary",
            width="stretch",
            disabled=current_analysis is None
        )


    # 기존 분석 결과 불러오기
    if load_button:

        if perspective_path.exists():

            try:

                with open(
                    perspective_path,
                    "r",
                    encoding="utf-8"
                ) as f:

                    saved_result = json.load(f)

                st.session_state["perspective_result"] = saved_result
                st.session_state["perspective_key"] = None
                st.session_state["perspective_origin"] = "saved"

                st.success(
                    "저장된 분석 결과를 불러왔습니다. "
                    "추가 API 비용이 발생하지 않았습니다."
                )

            except (OSError, ValueError):

                st.error("저장된 결과를 불러올 수 없습니다.")

        else:

            st.warning("저장된 관점 분석 결과가 없습니다.")


    # 새로운 관점 분석
    if perspective_button and current_analysis is not None:

        if not current_analysis.get("accepted_articles"):

            st.warning("관점 분석에 사용할 채택 기사가 없습니다.")

        else:

            # 중복 분석 방지를 위한 고유 키 생성
            perspective_key = hashlib.sha256(
                json.dumps(
                    current_analysis,
                    ensure_ascii=False,
                    sort_keys=True
                ).encode("utf-8")
            ).hexdigest()

            if (
                st.session_state.get("perspective_key")
                == perspective_key
                and "perspective_result" in st.session_state
            ):

                st.info(
                    "이미 분석한 결과를 재사용합니다. "
                    "추가 API 비용이 발생하지 않습니다."
                )

            else:

                st.session_state.pop("perspective_result", None)
                st.session_state.pop("perspective_key", None)

                try:

                    with st.spinner(
                        "이해관계자별 관점을 분석하고 있습니다..."
                    ):

                        perspective_result = analyze_perspectives(
                            current_analysis
                        )

                        st.session_state[
                            "perspective_result"
                        ] = perspective_result

                        st.session_state[
                            "perspective_key"
                        ] = perspective_key

                        st.session_state[
                            "perspective_origin"
                        ] = "new"

                    st.success("이해관계자별 관점 분석 완료!")

                except Exception as e:

                    st.error(
                        f"관점 분석 실패: {type(e).__name__}"
                    )

                    st.caption(
                        "오류 코드: "
                        + str(getattr(e, "code", None))
                    )


    # =====================================
    # 12. 관점 분석 결과 출력
    # =====================================

    if "perspective_result" in st.session_state:

        pr = st.session_state["perspective_result"]

        views = pr.get("perspectives", [])

        st.divider()

        st.subheader(pr["issue"])

        st.write("이슈 유형:", pr["category"])

        if st.session_state.get("perspective_origin") == "saved":

            st.info(
                "저장된 과거 분석 결과입니다. "
                "현재 수집한 뉴스와 다를 수 있습니다."
            )

        if issue.strip() and issue.strip() != pr["issue"]:

            st.warning(
                "현재 입력한 이슈와 표시된 분석 결과의 "
                "이슈가 서로 다릅니다."
            )

        # 주요 수치 표시
        c1, c2, c3 = st.columns(3)

        c1.metric("이해관계자", f"{len(views)}개")

        c2.metric(
            "활용 근거",
            f"{pr.get('evidence_count', 0)}개"
        )

        reported_count = sum(
            view["view_type"] == "reported"
            for view in views
        )

        c3.metric(
            "기사에서 확인된 입장",
            f"{reported_count}개"
        )

        # 입장 유형별 개수 계산
        stance_counts = {
            name: 0
            for name in STANCE_NAMES.values()
        }

        for view in views:

            name = STANCE_NAMES.get(
                view["stance"],
                "판단 불가"
            )

            stance_counts[name] += 1

        st.subheader("이해관계자 입장 분포")

        columns = st.columns(5)

        for col, (name, count) in zip(
            columns, stance_counts.items()
        ):

            col.metric(name, count)

        st.bar_chart(pd.Series(stance_counts))

        st.caption(
            "이 분포는 선정된 이해관계자의 분석 결과이며, "
            "실제 여론조사나 시장 참여자의 비율이 아닙니다."
        )

        # 입장 비교표
        st.subheader("이해관계자별 입장 비교")

        comparison = []

        for view in views:

            comparison.append({
                "이해관계자": view["stakeholder"],
                "입장": STANCE_NAMES.get(
                    view["stance"], "판단 불가"
                ),
                "입장 유형": VIEW_TYPE_NAMES.get(
                    view["view_type"], "정보 부족"
                ),
                "근거 개수": len(
                    view.get("evidence_ids", [])
                )
            })

        st.dataframe(
            pd.DataFrame(comparison),
            hide_index=True,
            width="stretch"
        )

        # 분석 결과 탭
        pt1, pt2, pt3, pt4 = st.tabs([
            "관점별 상세 분석",
            "종합 분석",
            "추가 확인 정보",
            "API 사용량"
        ])


        # 관점별 상세 분석
        with pt1:

            if views:

                stakeholder_names = [
                    view["stakeholder"]
                    for view in views
                ]

                selected_name = st.selectbox(
                    "이해관계자를 선택하세요.",
                    stakeholder_names,
                    key="perspective_selector"
                )

                selected_view = next(
                    view for view in views
                    if view["stakeholder"] == selected_name
                )

                with st.container(border=True):

                    st.subheader(selected_name)

                    stance = STANCE_NAMES.get(
                        selected_view["stance"],
                        "판단 불가"
                    )

                    st.metric("이슈에 대한 입장", stance)

                    view_type = VIEW_TYPE_NAMES.get(
                        selected_view["view_type"],
                        "정보 부족"
                    )

                    st.write("입장 유형:", view_type)

                    if selected_view["view_type"] == "inferred":

                        st.warning(
                            "AI가 자료를 기반으로 추론한 입장이며 "
                            "실제 공식 입장이 아닙니다."
                        )

                    elif selected_view["view_type"] == "insufficient":

                        st.info(
                            "제공된 자료만으로 입장을 "
                            "판단하기 어렵습니다."
                        )

                    st.markdown("#### 주요 관심사")
                    st.write(selected_view["main_interest"])

                    st.markdown("#### 관점별 해석")
                    st.write(selected_view["interpretation"])

                    bcol, rcol = st.columns(2)

                    with bcol:

                        st.markdown("#### 🟢 예상 이익")

                        benefits = selected_view.get(
                            "benefits", []
                        )

                        if benefits:

                            for benefit in benefits:
                                st.write("•", benefit)

                        else:

                            st.caption("확인 가능한 내용 부족")

                    with rcol:

                        st.markdown("#### 🔴 예상 위험")

                        risks = selected_view.get(
                            "risks", []
                        )

                        if risks:

                            for risk in risks:
                                st.write("•", risk)

                        else:

                            st.caption("확인 가능한 내용 부족")

                    st.divider()

                    st.markdown("#### 반론")
                    st.write(selected_view["counterargument"])

                    st.markdown("#### 불확실성")
                    st.write(selected_view["uncertainty"])


                # 근거 추적 기능
                st.subheader("🔎 판단 근거 추적")

                evidence_details = selected_view.get(
                    "evidence_details", []
                )

                if not evidence_details:

                    st.warning("연결된 판단 근거가 없습니다.")

                for evidence in evidence_details:

                    with st.expander(
                        evidence["evidence_id"]
                        + " | "
                        + evidence["title"]
                    ):

                        st.write(
                            "출처:",
                            evidence["source"]
                        )

                        st.write(
                            "발언 주체:",
                            evidence["speaker"]
                        )

                        st.write(
                            "핵심 주장:",
                            evidence["content"]
                        )

                        st.markdown("**영어 원문 근거**")

                        st.code(
                            evidence["original_evidence"],
                            language="text"
                        )

                        st.caption(
                            "검증 상태: 외부 검증 전"
                        )

                        url = str(evidence.get("url", ""))

                        if url.startswith(
                            ("https://", "http://")
                        ):

                            st.link_button(
                                "기사 원문 보기",
                                url
                            )


        # 종합 분석
        with pt2:

            st.subheader("AI 종합 해석")

            st.write(pr["overall_summary"])

            st.subheader("핵심 이해관계 충돌")

            for conflict in pr.get("key_conflicts", []):

                st.write("•", conflict)


        # 추가 확인 사항
        with pt3:

            st.subheader("추가 확인이 필요한 정보")

            for item in pr.get("missing_information", []):

                st.write("•", item)

            st.info(
                "공식 발표, 기업 공시, 전문가 인터뷰 등 "
                "추가 자료를 확보하면 분석의 근거를 "
                "보완할 수 있습니다."
            )


        # API 사용량
        with pt4:

            usage = pr.get("usage", {})

            if usage:

                input_tokens = usage["input_tokens"]
                output_tokens = usage["output_tokens"]

                u1, u2, u3 = st.columns(3)

                u1.metric("입력 토큰", input_tokens)
                u2.metric("출력 토큰", output_tokens)

                u3.metric(
                    "전체 토큰",
                    input_tokens + output_tokens
                )

                estimated_cost = (
                    input_tokens * 0.10
                    + output_tokens * 0.50
                ) / 1000000 * 1500

                st.metric(
                    "관점 분석 예상 비용",
                    f"{estimated_cost:.4f}원"
                )

                st.caption(
                    "이전에 설정한 모델 단가와 환율을 "
                    "기준으로 계산한 추정치입니다."
                )

                st.caption(
                    "저장된 결과를 불러온 경우에는 "
                    "과거 분석의 사용량을 표시합니다."
                )

            else:

                st.info("저장된 토큰 사용량 정보가 없습니다.")


        # 관점 분석 결과 다운로드
        st.download_button(
            "관점 분석 결과 JSON 다운로드",
            data=json.dumps(
                pr,
                ensure_ascii=False,
                indent=4
            ).encode("utf-8"),
            file_name="perspective_result.json",
            mime="application/json"
        )


    st.divider()

    st.caption(
        "PRISM AI v0.5 | Multi-Perspective Analysis"
    )
    # =====================================
    # 13. 동적 가중치 평가 대시보드
    # =====================================

    st.divider()

    st.header("⚖️ 동적 가중치 평가 엔진")

    st.caption(
        "이슈 유형 및 사용자 설정에 따라 "
        "정보 평가 기준을 동적으로 변경합니다."
    )

    weight_path = DATA_DIR / "weight_result.json"

    wc1, wc2 = st.columns(2)

    with wc1:

        load_weight_button = st.button(
            "📂 저장된 가중치 분석 불러오기",
            width="stretch"
        )

    with wc2:

        calculate_weight_button = st.button(
            "⚖️ 새로운 가중치 평가 시작",
            width="stretch",
            disabled=current_analysis is None
        )


    # 기존 평가 결과 불러오기
    if load_weight_button:

        if weight_path.exists():

            try:

                with open(
                    weight_path,
                    "r",
                    encoding="utf-8"
                ) as f:

                    saved_weights = json.load(f)

                st.session_state[
                    "weight_base_result"
                ] = saved_weights

                st.success(
                    "저장된 평가 결과를 불러왔습니다."
                )

            except (OSError, ValueError):

                st.error("평가 결과 불러오기 실패")

        else:

            st.warning("저장된 평가 결과가 없습니다.")


    # 새로운 가중치 평가
    if (
        calculate_weight_button
        and current_analysis is not None
    ):

        try:

            new_weight_result = evaluate_analysis(
                current_analysis
            )

            st.session_state[
                "weight_base_result"
            ] = new_weight_result

            st.success(
                "동적 가중치 평가 완료! "
                "추가 API 비용은 없습니다."
            )

        except Exception as e:

            st.error(
                f"평가 실패: {type(e).__name__}"
            )


    # =====================================
    # 14. 가중치 설정 및 실시간 재계산
    # =====================================

    if "weight_base_result" in st.session_state:

        base_result = st.session_state[
            "weight_base_result"
        ]

        st.subheader(base_result["issue"])

        st.caption(
            "기존 평가 유형: "
            + base_result["category"]
        )

        st.caption(
            "원본 평가 시점: "
            + base_result.get("evaluated_at", "불명")
        )

        if (
            issue.strip()
            and issue.strip() != base_result["issue"]
        ):

            st.warning(
                "현재 입력한 이슈와 저장된 "
                "평가 결과의 이슈가 다릅니다."
            )

        st.info(
            "가중치 계산에는 OpenAI API를 "
            "사용하지 않습니다. "
            "원본 평가 점수를 이용해 재계산합니다."
        )

        # 가중치 적용 유형 선택
        categories = list(
            WEIGHT_PROFILES.keys()
        )

        original_category = base_result["category"]

        default_index = (
            categories.index(original_category)
            if original_category in categories
            else categories.index("기타")
        )

        selected_category = st.selectbox(
            "가중치 적용 유형",
            categories,
            index=default_index,
            key="weight_category"
        )

        mode = st.radio(
            "가중치 설정 방식",
            [
                "이슈 유형별 자동 설정",
                "사용자 직접 설정"
            ],
            horizontal=True,
            key="weight_mode"
        )

        profile = WEIGHT_PROFILES[
            selected_category
        ]

        custom_weights = {}

        # 자동 가중치 적용
        if mode == "이슈 유형별 자동 설정":

            custom_weights = dict(
                zip(METRICS, profile)
            )

        # 사용자 직접 가중치 설정
        else:

            if st.button(
                "기본 가중치 초기화",
                key="reset_weight_button"
            ):

                for metric, value in zip(
                    METRICS, profile
                ):

                    widget_key = (
                        "weight_"
                        + selected_category
                        + "_"
                        + metric
                    )

                    st.session_state[
                        widget_key
                    ] = value

            for metric, value in zip(
                METRICS, profile
            ):

                widget_key = (
                    "weight_"
                    + selected_category
                    + "_"
                    + metric
                )

                custom_weights[metric] = st.slider(
                    METRIC_NAMES[metric],
                    min_value=0,
                    max_value=100,
                    value=value,
                    key=widget_key
                )

        total_weight = sum(
            custom_weights.values()
        )

        st.caption(
            f"사용자 설정 가중치 합계: "
            f"{total_weight}"
        )

        if total_weight <= 0:

            st.warning(
                "최소 하나 이상의 가중치를 "
                "설정해야 합니다."
            )

        else:

            # API 호출 없이 실시간 재계산
            wr = recalculate_weights(
                base_result,
                custom_weights
            )

            wr["weight_profile_category"] = (
                selected_category
            )

            # 평가 결과 요약
            st.divider()

            st.subheader("📊 가중치 평가 결과")

            m1, m2, m3, m4 = st.columns(4)

            m1.metric(
                "전체 핵심 정보",
                wr["total_claims"]
            )

            m2.metric(
                "평가 완료",
                wr["evaluated_count"]
            )

            m3.metric(
                "평가 보류",
                wr["excluded_count"]
            )

            m4.metric(
                "평균 평가 점수",
                (
                    f"{wr['average_score']:.2f}"
                    if wr["average_score"] is not None
                    else "평가 불가"
                )
            )


            # 정규화 가중치 표시
            st.subheader("적용된 가중치")

            weight_rows = []

            for metric in METRICS:

                percentage = (
                    wr["applied_weights"][metric]
                    * 100
                )

                st.write(
                    f"{METRIC_NAMES[metric]}: "
                    f"{percentage:.2f}%"
                )

                st.progress(
                    wr["applied_weights"][metric]
                )

                weight_rows.append({
                    "평가 항목": METRIC_NAMES[metric],
                    "적용 가중치": round(
                        percentage, 2
                    )
                })

            st.dataframe(
                pd.DataFrame(weight_rows),
                hide_index=True,
                width="stretch"
            )


            # =====================================
            # 15. 근거별 순위 비교
            # =====================================

            st.subheader("🏆 핵심 정보 평가 순위")

            ranking_rows = []

            for rank, item in enumerate(
                wr["evaluated_claims"], start=1
            ):

                ranking_rows.append({
                    "순위": rank,
                    "근거 ID": item["evidence_id"],
                    "정보 내용": item["content"],
                    "출처": item["source"],
                    "기존 점수": item["original_score"],
                    "변경 점수": item["final_score"],
                    "점수 변화": item["score_change"]
                })

            if ranking_rows:

                ranking_df = pd.DataFrame(
                    ranking_rows
                )

                st.dataframe(
                    ranking_df,
                    hide_index=True,
                    width="stretch"
                )

                # 기존 점수와 변경 점수 비교
                comparison_chart = ranking_df[
                    [
                        "근거 ID",
                        "기존 점수",
                        "변경 점수"
                    ]
                ].set_index("근거 ID")

                st.bar_chart(comparison_chart)

            else:

                st.info("평가 가능한 근거가 없습니다.")


            # =====================================
            # 16. 개별 근거 상세 평가
            # =====================================

            st.subheader("🔍 개별 근거 상세 평가")

            for item in wr["evaluated_claims"]:

                title = (
                    item["evidence_id"]
                    + " | "
                    + str(item["final_score"])
                    + "점"
                )

                with st.expander(title):

                    st.write(item["content"])

                    st.caption(
                        "출처: " + item["source"]
                    )

                    st.caption(
                        "발언 주체: "
                        + item["speaker"]
                    )

                    s1, s2 = st.columns(2)

                    s1.metric(
                        "기존 평가 점수",
                        item["original_score"]
                    )

                    s2.metric(
                        "변경 평가 점수",
                        item["final_score"],
                        delta=item["score_change"],
                        delta_color="off"
                    )

                    detail_rows = []

                    for metric in METRICS:

                        detail_rows.append({
                            "평가 항목": (
                                METRIC_NAMES[metric]
                            ),
                            "평가 점수": (
                                item["scores"][metric]
                            ),
                            "가중치(%)": round(
                                item["weights"][metric]
                                * 100,
                                2
                            ),
                            "반영 점수": (
                                item["contributions"][metric]
                            ),
                            "평가 이유": (
                                item["reasons"][metric]
                            )
                        })

                    st.dataframe(
                        pd.DataFrame(detail_rows),
                        hide_index=True,
                        width="stretch"
                    )

                    st.markdown("**원문 근거**")

                    st.code(
                        item["evidence"],
                        language="text"
                    )

                    st.caption(
                        "검증 상태: 외부 검증 전"
                    )

                    url = str(
                        item.get("url", "")
                    )

                    if url.startswith(
                        ("https://", "http://")
                    ):

                        st.link_button(
                            "기사 원문 보기",
                            url
                        )


            # 평가 보류 정보 표시
            with st.expander("평가 보류 정보"):

                excluded = wr.get(
                    "excluded_claims", []
                )

                if not excluded:

                    st.caption(
                        "평가 보류 정보가 없습니다."
                    )

                for item in excluded:

                    st.write(
                        item["evidence_id"],
                        item["content"]
                    )

                    st.warning(
                        "원문 근거 일치 여부 확인 필요"
                    )


            # 변경된 평가 결과 다운로드
            st.download_button(
                "가중치 평가 결과 JSON 다운로드",
                data=json.dumps(
                    wr,
                    ensure_ascii=False,
                    indent=4
                ).encode("utf-8"),
                file_name="weight_result_custom.json",
                mime="application/json"
            )

            st.caption(
                "현재 평가 점수는 초기 규칙 기반 "
                "정보 평가 지표입니다. "
                "사실일 확률이나 주가 상승 확률을 "
                "의미하지 않습니다."
            )


    st.divider()

    st.caption(
        "PRISM AI v0.6 | Dynamic Weight Engine"
    )
    # =====================================
    # 17. 실시간 통합 분석 대시보드
    # =====================================

    st.divider()

    st.header("💎 PRISM AI 통합 분석")

    st.caption(
        "이해관계자별 관점 분석과 "
        "동적 가중치 평가를 통합합니다."
    )

    INTEGRATED_STANCES = {
        "positive": "긍정적",
        "negative": "부정적",
        "neutral": "중립적",
        "mixed": "복합적",
        "unknown": "판단 불가"
    }

    INTEGRATED_VIEW_TYPES = {
        "reported": "기사에서 확인된 입장",
        "inferred": "AI 추론",
        "insufficient": "정보 부족"
    }


    # =====================================
    # 18. 저장된 분석 데이터 불러오기
    # =====================================

    if st.button(
        "📂 저장된 통합 분석 자료 불러오기",
        key="load_integration_data",
        width="stretch"
    ):

        try:

            with open(
                DATA_DIR / "perspective_result.json",
                "r",
                encoding="utf-8"
            ) as f:

                saved_perspectives = json.load(f)

            with open(
                DATA_DIR / "weight_result.json",
                "r",
                encoding="utf-8"
            ) as f:

                saved_weight_result = json.load(f)

            # 서로 다른 이슈 연결 방지
            if (
                saved_perspectives["issue"]
                != saved_weight_result["issue"]
            ):

                raise ValueError(
                    "저장된 분석 결과의 이슈가 서로 다릅니다."
                )

            st.session_state[
                "perspective_result"
            ] = saved_perspectives

            st.session_state[
                "perspective_origin"
            ] = "saved"

            st.session_state[
                "perspective_key"
            ] = None

            st.session_state[
                "weight_base_result"
            ] = saved_weight_result

            st.rerun()

        except (
            OSError,
            ValueError,
            KeyError
        ) as e:

            st.error(
                f"자료 불러오기 실패: {e}"
            )


    # =====================================
    # 19. 분석 가능 여부 확인
    # =====================================

    integration_pr = st.session_state.get(
        "perspective_result"
    )

    integration_base = st.session_state.get(
        "weight_base_result"
    )

    if integration_pr is None:

        st.info(
            "먼저 이해관계자별 관점 분석 결과를 "
            "불러오거나 실행해주세요."
        )

    elif integration_base is None:

        st.info(
            "먼저 동적 가중치 평가 결과를 "
            "불러오거나 실행해주세요."
        )

    elif (
        integration_pr["issue"]
        != integration_base["issue"]
    ):

        st.warning(
            "관점 분석과 가중치 평가의 이슈가 "
            "서로 다릅니다."
        )

    elif (
        issue.strip()
        and issue.strip() != integration_pr["issue"]
    ):

        st.warning(
            "현재 입력한 이슈와 통합 분석 자료가 "
            "서로 다릅니다."
        )

    elif (
        sum(custom_weights.values()) <= 0
    ):

        st.warning(
            "최소 하나 이상의 가중치를 설정해야 합니다."
        )

    else:

        try:

            # 현재 설정된 가중치로 재계산
            integration_wr = recalculate_weights(
                integration_base,
                custom_weights
            )

            integration_wr[
                "weight_profile_category"
            ] = selected_category

            # 최초 평가 결과
            original_integrated = integrate_analysis(
                integration_pr,
                integration_base,
                save=False
            )

            # 현재 가중치를 적용한 통합 결과
            ir = integrate_analysis(
                integration_pr,
                integration_wr,
                save=False
            )

            st.session_state[
                "integrated_result"
            ] = ir

            # 기존 관점별 점수 연결
            original_scores = {
                view["stakeholder"]: view["support_score"]
                for view in original_integrated[
                    "integrated_views"
                ]
            }


            # =================================
            # 20. 통합 분석 요약
            # =================================

            st.subheader(ir["issue"])

            st.caption(
                "이슈 유형: " + ir["category"]
            )

            st.caption(
                "가중치 적용 유형: "
                + ir["weight_profile_category"]
            )

            st.info(
                "가중치를 변경하면 통합 평가 점수가 "
                "자동으로 재계산됩니다. "
                "추가 OpenAI API 비용은 없습니다."
            )

            ic1, ic2, ic3, ic4 = st.columns(4)

            ic1.metric(
                "이해관계자",
                ir["stakeholder_count"]
            )

            ic2.metric(
                "평가 완료",
                ir["evaluated_count"]
            )

            ic3.metric(
                "평가 보류",
                ir["withheld_count"]
            )

            ic4.metric(
                "추가 API 토큰",
                0
            )

            integrated_views = ir[
                "integrated_views"
            ]


            # =================================
            # 21. 적용 가중치 표시
            # =================================

            with st.expander("현재 적용된 가중치"):

                for metric in METRICS:

                    percentage = (
                        ir["applied_weights"][metric]
                        * 100
                    )

                    st.write(
                        f"{METRIC_NAMES[metric]}: "
                        f"{percentage:.2f}%"
                    )

                    st.progress(
                        ir["applied_weights"][metric]
                    )


            # =================================
            # 22. 이해관계자별 비교표
            # =================================

            st.subheader(
                "📊 이해관계자별 통합 평가"
            )

            integrated_rows = []

            for view in integrated_views:

                current_score = view[
                    "support_score"
                ]

                original_score = original_scores.get(
                    view["stakeholder"]
                )

                if (
                    current_score is not None
                    and original_score is not None
                ):

                    score_change = round(
                        current_score
                        - original_score,
                        2
                    )

                else:

                    score_change = None

                integrated_rows.append({

                    "이해관계자": view["stakeholder"],

                    "입장": INTEGRATED_STANCES.get(
                        view["stance"],
                        "판단 불가"
                    ),

                    "입장 유형": INTEGRATED_VIEW_TYPES.get(
                        view["view_type"],
                        "정보 부족"
                    ),

                    "기존 점수": original_score,

                    "현재 점수": current_score,

                    "점수 변화": score_change,

                    "연결 근거": view[
                        "matched_evidence_count"
                    ],

                    "활용 기사": view[
                        "article_count"
                    ],

                    "출처 개수": view[
                        "source_count"
                    ],

                    "자료 충분성": view[
                        "sufficiency"
                    ]
                })

            integrated_df = pd.DataFrame(
                integrated_rows
            )

            if not integrated_df.empty:

                st.dataframe(
                    integrated_df,
                    hide_index=True,
                    width="stretch"
                )

                # 평가 가능한 관점만 그래프 표시
                chart_df = integrated_df[
                    integrated_df[
                        "현재 점수"
                    ].notna()
                ]

                if not chart_df.empty:

                    st.subheader(
                        "기존 점수와 현재 점수 비교"
                    )

                    st.bar_chart(
                        chart_df[
                            [
                                "이해관계자",
                                "기존 점수",
                                "현재 점수"
                            ]
                        ].set_index("이해관계자"),
                        stack=False
                    )


            # =================================
            # 23. 관점별 세부 평가
            # =================================

            st.subheader(
                "🔎 관점별 세부 평가"
            )

            if integrated_views:

                integrated_names = [
                    view["stakeholder"]
                    for view in integrated_views
                ]

                selected_integrated_name = st.selectbox(
                    "분석할 이해관계자를 선택하세요.",
                    integrated_names,
                    key="integrated_selector"
                )

                iv = next(
                    view
                    for view in integrated_views
                    if view["stakeholder"]
                    == selected_integrated_name
                )

                with st.container(border=True):

                    st.subheader(
                        selected_integrated_name
                    )

                    vc1, vc2, vc3 = st.columns(3)

                    vc1.metric(
                        "이슈에 대한 입장",
                        INTEGRATED_STANCES.get(
                            iv["stance"],
                            "판단 불가"
                        )
                    )

                    current_score = iv[
                        "support_score"
                    ]

                    original_score = (
                        original_scores.get(
                            selected_integrated_name
                        )
                    )

                    if current_score is not None:

                        delta = (
                            round(
                                current_score
                                - original_score,
                                2
                            )
                            if original_score is not None
                            else None
                        )

                        vc2.metric(
                            "근거 평가 점수",
                            f"{current_score:.2f}점",
                            delta=delta,
                            delta_color="off"
                        )

                        st.progress(
                            current_score / 100
                        )

                    else:

                        vc2.metric(
                            "근거 평가 점수",
                            "평가 보류"
                        )

                    vc3.metric(
                        "입장 유형",
                        INTEGRATED_VIEW_TYPES.get(
                            iv["view_type"],
                            "정보 부족"
                        )
                    )

                    st.write(
                        "자료 충분성:",
                        iv["sufficiency"]
                    )

                    if iv["view_type"] == "inferred":

                        st.warning(
                            "AI가 자료를 바탕으로 "
                            "추론한 입장입니다."
                        )

                    if (
                        iv["evaluation_status"]
                        == "withheld"
                    ):

                        st.warning(
                            "근거 부족 또는 연결 불일치로 "
                            "평가가 보류되었습니다."
                        )

                    st.markdown("#### 주요 관심사")

                    st.write(iv["main_interest"])

                    st.markdown("#### 관점별 해석")

                    st.write(iv["interpretation"])

                    benefit_col, risk_col = (
                        st.columns(2)
                    )

                    with benefit_col:

                        st.markdown("#### 예상 이익")

                        for benefit in iv.get(
                            "benefits", []
                        ):

                            st.write("•", benefit)

                        if not iv.get("benefits"):

                            st.caption("자료 부족")

                    with risk_col:

                        st.markdown("#### 예상 위험")

                        for risk in iv.get(
                            "risks", []
                        ):

                            st.write("•", risk)

                        if not iv.get("risks"):

                            st.caption("자료 부족")

                    st.markdown("#### 반론")

                    st.write(iv["counterargument"])

                    st.markdown("#### 불확실성")

                    st.write(iv["uncertainty"])


                # =================================
                # 24. 근거 및 기사별 점수 추적
                # =================================

                st.subheader("판단 근거 평가")

                ec1, ec2, ec3 = st.columns(3)

                ec1.metric(
                    "연결 근거",
                    iv["matched_evidence_count"]
                )

                ec2.metric(
                    "활용 기사",
                    iv["article_count"]
                )

                ec3.metric(
                    "출처 다양성",
                    iv["source_count"]
                )

                if iv.get("article_scores"):

                    article_df = pd.DataFrame(
                        iv["article_scores"]
                    )

                    article_df = article_df.rename(
                        columns={
                            "article_id": "기사 ID",
                            "claim_count": "근거 개수",
                            "article_score": "기사 평가 점수"
                        }
                    )

                    st.dataframe(
                        article_df,
                        hide_index=True,
                        width="stretch"
                    )

                    st.caption(
                        "한 기사에서 여러 근거가 "
                        "추출되더라도 기사별 평균을 "
                        "먼저 계산합니다."
                    )

                for evidence in iv.get(
                    "matched_evidence", []
                ):

                    evidence_title = (
                        evidence["evidence_id"]
                        + " | "
                        + str(evidence["final_score"])
                        + "점"
                    )

                    with st.expander(evidence_title):

                        st.write(evidence["content"])

                        st.caption(
                            "출처: "
                            + evidence["source"]
                        )

                        st.caption(
                            "발언 주체: "
                            + evidence["speaker"]
                        )

                        st.markdown("**세부 평가 점수**")

                        for metric in METRICS:

                            st.write(
                                METRIC_NAMES[metric],
                                ":",
                                evidence["scores"][metric],
                                "점"
                            )

                        st.markdown("**원문 근거**")

                        st.code(
                            evidence["evidence"],
                            language="text"
                        )

                        url = str(
                            evidence.get("url", "")
                        )

                        if url.startswith(
                            ("https://", "http://")
                        ):

                            st.link_button(
                                "기사 원문 보기",
                                url
                            )

                        st.caption(
                            "검증 상태: 외부 검증 전"
                        )

                if iv.get("unmatched_evidence_ids"):

                    st.warning(
                        "연결하지 못한 근거: "
                        + ", ".join(
                            iv["unmatched_evidence_ids"]
                        )
                    )


            # =================================
            # 25. 종합 이슈 분석
            # =================================

            st.divider()

            st.subheader("📝 종합 이슈 분석")

            st.write(
                ir["overall_summary"]
            )

            st.caption(
                "기존 AI 종합 해석입니다. "
                "가중치 변경은 근거 평가 점수에만 "
                "반영되며 AI 해석을 재생성하지 않습니다."
            )

            st.markdown("#### 핵심 이해관계 충돌")

            for conflict in ir.get(
                "key_conflicts", []
            ):

                st.write("•", conflict)

            st.markdown("#### 추가 확인이 필요한 정보")

            for item in ir.get(
                "missing_information", []
            ):

                st.write("•", item)


            # =================================
            # 26. 통합 분석 결과 저장
            # =================================

            if st.button(
                "💾 현재 통합 분석 결과 저장",
                key="save_integrated_result"
            ):

                with open(
                    DATA_DIR / "integrated_result.json",
                    "w",
                    encoding="utf-8"
                ) as f:

                    json.dump(
                        ir,
                        f,
                        ensure_ascii=False,
                        indent=4
                    )

                st.success(
                    "통합 분석 결과가 저장되었습니다."
                )

            st.download_button(
                "통합 분석 결과 JSON 다운로드",
                data=json.dumps(
                    ir,
                    ensure_ascii=False,
                    indent=4
                ).encode("utf-8"),
                file_name="integrated_result.json",
                mime="application/json",
                key="download_integrated_result"
            )

            st.caption(
                "근거 평가 점수는 정보의 사실 여부, "
                "특정 입장의 정당성 또는 "
                "주가 상승 확률을 의미하지 않습니다."
            )

        except (
            ValueError,
            KeyError,
            TypeError,
            OSError
        ) as e:

            st.error(
                f"통합 분석 실패: {e}"
            )


    st.divider()

    st.caption(
        "PRISM AI v0.7 | Integrated Analysis Engine"
    )


def multi_app():
    from config import DATA_DIR
    from weights import evaluate_analysis, recalculate_weights, METRICS, METRIC_NAMES, WEIGHT_PROFILES
    from integrator import integrate_analysis
    from collections import Counter
    from pathlib import Path
    data_dir = Path(DATA_DIR)
    names = {'news':'일반 언론 보도','corporate_official':'기업 공식 발표','regulatory_filing':'기업 공식 공시','government_official':'정부 공식 자료'}
    stances = {'positive':'긍정적','negative':'부정적','neutral':'중립적','mixed':'복합적','unknown':'판단 불가'}
    kinds = {'reported':'자료에서 확인된 입장','inferred':'AI 추론','insufficient':'정보 부족'}
    claim_names = {'fact_claim':'사실 주장','opinion':'의견','forecast':'전망','inference':'추론','unverified':'미확인 정보'}
    s = st.session_state.setdefault('prism_multi_v1', {})
    st.title('🔷 PRISM AI')
    st.caption('v1.0 · 다중 출처 경제 이슈 분석 플랫폼 | NVIDIA (NVDA)')
    st.sidebar.caption('수집 기간: 각 수집 모듈의 기존 설정 사용 (공시·정부 자료 90일 등).')
    issue = st.sidebar.text_input('분석 이슈', value='중국 반도체 수출 규제', key='multi_issue').strip()
    limit = st.sidebar.slider('최대 AI 분석 자료 수', 1, 10, 10, key='multi_limit')
    consent = st.sidebar.checkbox('유료 AI 분석 실행에 동의', key='multi_consent')
    st.sidebar.info('AI 심층 분석과 관점 분석 버튼만 OpenAI API를 호출할 수 있습니다. 나머지는 로컬 연산 또는 자료 수집입니다.')
    if s.get('issue') != issue:
        s.clear(); s['issue'] = issue
    def read_json(name):
        with (data_dir / name).open(encoding='utf-8-sig') as f:
            return json.load(f)
    def write_json(name, value):
        p = data_dir / name
        tmp = p.with_suffix('.tmp')
        tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False), encoding='utf-8')
        tmp.replace(p)
    def clear(*keys):
        for k in keys: s.pop(k, None)
    def check_issue(obj):
        if obj.get('issue') != issue: raise ValueError('저장된 결과의 이슈가 현재 입력과 다릅니다.')
    def check_child(obj, analysis):
        check_issue(obj)
        if obj.get('analysis_mode') != 'multi_source' or not analysis.get('analysis_key') or obj.get('source_analysis_key') != analysis.get('analysis_key'):
            raise ValueError('원본 분석 식별키 또는 분석 모드가 일치하지 않습니다.')
    def digest(df):
        return hashlib.sha256((issue+'\n'+df.to_json(orient='records',force_ascii=False)).encode('utf-8')).hexdigest()
    def download_json(label,obj,filename,key):
        st.download_button(label,json.dumps(obj,ensure_ascii=False,indent=2).encode('utf-8'),filename,'application/json',key=key)
    def download_csv(label,df,filename,key):
        st.download_button(label,df.to_csv(index=False).encode('utf-8-sig'),filename,'text/csv',key=key)
    def table(df):
        st.dataframe(df,hide_index=True,use_container_width=True)
    def show_url(obj,label='원문 링크'):
        url=str(obj.get('url') or '')
        if url.startswith(('https://','http://')): st.markdown(f'[{label}]({url})')
    def action(label, fn):
        try:
            with st.spinner(label+' 중...'): fn()
            st.success(label+' 완료')
        except Exception as exc:
            # Avoid printing API keys or sensitive request details.
            if isinstance(exc,(ValueError,KeyError,FileNotFoundError,TypeError)):
                st.error(f'{label} 실패: {type(exc).__name__}: {exc}')
            else:
                st.error(f'{label} 실패: {type(exc).__name__} (상태 코드: {getattr(exc,"status_code",None)})')
    def load_saved():
        # Load into a temporary mapping first; do not mix generations.
        loaded={}
        for k, filename in [('collection','collection_report.json'),('filter_report','balanced_report.json'),('analysis','multi_analysis_result.json'),('perspective','multi_perspective_result.json'),('weight','multi_weight_result.json')]:
            if not (data_dir/filename).exists(): continue
            obj=read_json(filename); check_issue(obj); loaded[k]=obj
        for k, filename, report in [('raw','combined_news.csv','collection'),('selected','balanced_news.csv','filter_report')]:
            if report not in loaded or not (data_dir/filename).exists(): continue
            df=pd.read_csv(data_dir/filename,dtype=str,keep_default_na=False)
            if 'collection_issue' not in df or not df['collection_issue'].eq(issue).all():
                raise ValueError(filename+' 수집 이슈 불일치')
            if k=='raw' and len(df)!=loaded[report].get('total_records'): raise ValueError('수집 건수 불일치')
            if k=='selected' and len(df)!=loaded[report].get('selected_count'): raise ValueError('선별 건수 불일치')
            loaded[k]=df
        a=loaded.get('analysis')
        if a:
            if not a.get('analysis_key'): raise ValueError('AI 원본 식별키 누락')
            for k in ('perspective','weight'):
                if k in loaded: check_child(loaded[k],a)
        elif 'perspective' in loaded or 'weight' in loaded:
            raise ValueError('원본 AI 분석 파일이 없습니다.')
        if not loaded: raise ValueError('저장된 분석 자료가 없습니다.')
        # Do not infer that a saved CSV is the exact input of an existing AI result.
        s.clear(); s.update(loaded); s['issue']=issue; s['origin']='saved'
    if st.sidebar.button('📂 저장된 다중 출처 결과 불러오기',key='multi_load',disabled=not issue):
        action('저장 결과 불러오기 (API 0회)',load_saved)
    if s.get('origin')=='saved': st.info('저장된 결과를 표시합니다. 수집 CSV와 기존 AI 분석의 생성 시점은 다를 수 있습니다. 새 선별을 실행하면 이후 분석을 새로 연결합니다.')
    def collect():
        from multi_collector import collect_all_sources
        df,report=collect_all_sources(issue)
        check_issue(report)
        clear('raw','collection','selected','filter_report','analysis','perspective','weight','analysis_input','origin')
        s.update(raw=df,collection=report)
    def select():
        from balanced_filter import select_balanced_news
        df,report=select_balanced_news(s['raw'],issue,max_articles=limit)
        check_issue(report)
        df.to_csv(data_dir/'balanced_news.csv',index=False,encoding='utf-8-sig')
        write_json('balanced_report.json',report)
        clear('analysis','perspective','weight','analysis_input','origin')
        s.update(selected=df,filter_report=report)
    def analyze():
        from multi_analyzer import analyze_multi_sources
        df=s['selected']; key=digest(df)
        if s.get('analysis_input')==key and s.get('analysis'):
            st.info('현재 세션의 동일 분석 결과 재사용'); return
        a=analyze_multi_sources(df,issue,use_cache=True,confirm=False)
        if a is None: raise ValueError('분석 결과가 없습니다.')
        check_issue(a)
        clear('perspective','weight','origin')
        s.update(analysis=a,analysis_input=key)
        record_usage('심층 분석',a)
    def perspective():
        from perspectives import analyze_perspectives
        p=analyze_perspectives(s['analysis'],use_cache=True,confirm=False)
        if p is None: raise ValueError('관점 분석 결과가 없습니다.')
        check_child(p,s['analysis']); s['perspective']=p
        record_usage('관점 분석',p)
    def weigh():
        w=evaluate_analysis(s['analysis']); check_child(w,s['analysis']); s['weight']=w
    def record_usage(label,obj):
        history=st.session_state.setdefault('prism_multi_usage',[])
        u=obj.get('usage') or {}
        history.append({'단계':label,'이슈':issue,'캐시':bool(obj.get('cache_used')),'토큰':obj.get('current_api_tokens',u.get('total_tokens'))})
    # Only explicit button clicks invoke network or AI stages.
    a=s.get('analysis'); selected=s.get('selected')
    cols=st.columns(5)
    if cols[0].button('1. 자료 수집',key='multi_collect',disabled=not issue): action('자료 수집',collect)
    if cols[1].button('2. 균형 선별',key='multi_select',disabled=s.get('raw') is None or not issue): action('균형 선별',select)
    selected=s.get('selected')
    if cols[2].button('3. AI 심층 분석',key='multi_ai',disabled=not consent or selected is None or selected.empty or len(selected)>limit or not issue): action('AI 심층 분석',analyze)
    a=s.get('analysis'); ready=bool(a and a.get('accepted_articles'))
    if cols[3].button('4. 관점 분석',key='multi_perspective',disabled=not consent or not ready): action('관점 분석',perspective)
    if cols[4].button('5. 근거 평가',key='multi_weight',disabled=not ready): action('근거 평가',weigh)
    raw=s.get('raw'); a=s.get('analysis'); p=s.get('perspective'); w=s.get('weight')
    summary=st.columns(4)
    summary[0].metric('수집 자료',len(raw) if raw is not None else '—')
    summary[1].metric('채택 자료',a.get('accepted_count',0) if a else '—')
    summary[2].metric('원문 일치 근거',a.get('matched_claim_count',0) if a else '—')
    summary[3].metric('이해관계자',len(p.get('perspectives',[])) if p else '—')
    tabs=st.tabs(['통합 분석','데이터 수집','AI 분석','관점 분석','동적 가중치','API 사용량'])
    wr=None; ir=None; base_ir=None
    with tabs[4]:
        if w:
            categories=list(WEIGHT_PROFILES); cat=w.get('category','기타')
            cat=st.selectbox('가중치 적용 유형',categories,index=categories.index(cat) if cat in categories else categories.index('기타'),key='multi_weight_category')
            profile=WEIGHT_PROFILES[cat]
            custom=st.radio('설정 방식',['자동','직접 설정'],horizontal=True,key='multi_weight_mode')
            vals=dict(zip(METRICS,profile))
            if custom=='직접 설정':
                if st.button('기본 가중치 초기화',key='multi_reset_weights'):
                    for m,v in vals.items(): st.session_state[f'multi_slider_{cat}_{m}']=int(v)
                vals={m:st.slider(METRIC_NAMES[m],0,100,int(v),key=f'multi_slider_{cat}_{m}') for m,v in vals.items()}
            if sum(vals.values())<=0: st.warning('최소 하나의 가중치를 설정하세요.')
            else:
                try:
                    check_child(w,a); wr=recalculate_weights(w,vals); wr['weight_profile_category']=cat
                    st.caption('가중치 변경은 추가 API 호출 없이 계산됩니다.')
                    st.metric('평균 근거 평가 점수',wr.get('average_score') if wr.get('average_score') is not None else '평가 보류')
                    table(pd.DataFrame([{'항목':METRIC_NAMES[m],'가중치(%)':round(wr['applied_weights'][m]*100,2)} for m in METRICS]))
                    rows=[{'근거 ID':x['evidence_id'],'출처':x.get('source'),'기존 점수':x.get('original_score',x['final_score']),'현재 점수':x['final_score'],'변화':x.get('score_change',0)} for x in wr.get('evaluated_claims',[])]
                    if rows:
                        d=pd.DataFrame(rows); table(d); st.bar_chart(d.set_index('근거 ID')[['기존 점수','현재 점수']])
                    for x in wr.get('evaluated_claims',[]):
                        with st.expander(f"{x['evidence_id']} | {x['final_score']}점"):
                            st.write(x.get('content','')); st.code(x.get('evidence',''),language='text')
                            table(pd.DataFrame([{'항목':METRIC_NAMES[m],'점수':x['scores'][m],'반영':x['contributions'][m],'이유':x['reasons'][m]} for m in METRICS])); show_url(x)
                    with st.expander('제외 근거'): st.write(wr.get('excluded_claims',[]))
                    download_json('가중치 결과 다운로드',wr,'multi_weight_result_custom.json','multi_dw')
                except Exception as exc: st.error(f'가중치 계산 실패: {exc}')
        else: st.info('먼저 근거 평가를 실행하거나 저장 결과를 불러오세요.')
    with tabs[0]:
        if p and wr and a:
            try:
                check_child(p,a); check_child(w,a)
                base_ir=integrate_analysis(p,w,save=False); ir=integrate_analysis(p,wr,save=False)
                old={x['stakeholder']:x['support_score'] for x in base_ir['integrated_views']}
                c=st.columns(3); c[0].metric('평가 완료',ir['evaluated_count']); c[1].metric('평가 보류',ir['withheld_count']); c[2].metric('근거 연결 오류',sum(len(x['unmatched_evidence_ids']) for x in ir['integrated_views']))
                st.write(ir.get('overall_summary',''))
                rows=[]
                for x in ir['integrated_views']:
                    b=old.get(x['stakeholder']); v=x['support_score']
                    rows.append({'이해관계자':x['stakeholder'],'입장':stances.get(x['stance'],'판단 불가'),'입장 유형':kinds.get(x['view_type'],'정보 부족'),'기존 점수':b,'현재 점수':v,'변화':round(v-b,2) if v is not None and b is not None else None,'서로 다른 원문':x.get('unique_documents',x['article_count']),'자료 충분성':x['sufficiency']})
                d=pd.DataFrame(rows); table(d)
                valid=d[d['현재 점수'].notna()]
                if not valid.empty: st.bar_chart(valid.set_index('이해관계자')[['기존 점수','현재 점수']])
                for x in ir['integrated_views']:
                    with st.expander(x['stakeholder']+' | '+(str(x['support_score'])+'점' if x['support_score'] is not None else '평가 보류')):
                        st.write(x['interpretation']); st.write('자료 충분성:',x['sufficiency']); st.write('출처 유형별 근거:',{names.get(k,k):v for k,v in x.get('source_type_counts',{}).items()}); table(pd.DataFrame(x.get('article_scores',[])))
                        for e in x.get('matched_evidence',[]): st.write(e['evidence_id'],e['content']); st.code(e['evidence'],language='text'); show_url(e)
                        if x['unmatched_evidence_ids']: st.warning('연결 불가: '+', '.join(x['unmatched_evidence_ids']))
                st.write('핵심 갈등',ir.get('key_conflicts',[])); st.write('추가 확인 정보',ir.get('missing_information',[]))
                if st.button('현재 통합 결과 저장',key='multi_save_integrated'):
                    action('통합 결과 저장',lambda:integrate_analysis(p,wr,save=True))
                download_json('통합 결과 다운로드',ir,'multi_integrated_result.json','multi_di')
                st.caption('가중치 변경은 점수만 재계산합니다. 기존 AI 해석은 재생성하지 않습니다.')
            except Exception as exc: st.error(f'통합 평가 실패: {exc}')
        else: st.info('관점 분석과 근거 평가가 준비되면 자동으로 통합 평가합니다.')
    with tabs[1]:
        for k,title in [('collection','수집 보고서'),('filter_report','균형 선별 보고서')]:
            if s.get(k):
                report=s[k]; st.subheader(title)
                if k=='collection':
                    counts=report.get('provider_counts',{}); status=report.get('collection_status',[])
                    if counts: st.bar_chart(pd.Series(counts))
                    if status: table(pd.DataFrame(status))
                else:
                    table(pd.DataFrame([{'출처':names.get(t,t),'후보':report.get('candidate_counts',{}).get(t,0),'목표':report.get('target_quotas',{}).get(t,0),'실제':report.get('actual_counts',{}).get(t,0)} for t in names]))
                with st.expander(title+' 상세'): st.json(report)
        for k,title,filename in [('raw','전체 수집 자료','combined_news.csv'),('selected','균형 선별 자료','balanced_news.csv')]:
            df=s.get(k)
            if df is not None:
                st.subheader(title+f' ({len(df)}개)'); cols=[c for c in ['headline','source','source_type','datetime','selection_score','matched_keywords','selection_reason','url'] if c in df]; table(df[cols]); download_csv(title+' 다운로드',df,filename,'multi_csv_'+k)
    with tabs[2]:
        if a:
            st.write('AI 분석:',a.get('input_article_count'),' / 채택:',a.get('accepted_count'),' / 제외:',a.get('rejected_count'))
            st.write(a.get('overall_summary',''))
            for x in a.get('accepted_articles',[]):
                with st.expander(x.get('translated_title') or x.get('headline','자료')):
                    st.caption(f"{x.get('source','')} | {names.get(x.get('source_type'),x.get('source_type',''))} | {x.get('datetime','')} | {x.get('content_level','')}")
                    st.write(x.get('summary_ko','')); st.write('관련성:',x.get('relevance_score'),x.get('reason','')); show_url(x)
                    for c in x.get('claims',[]):
                        st.write(claim_names.get(c.get('type'),'기타'),c.get('content','')); st.caption('발언 주체: '+str(c.get('speaker',''))); st.code(c.get('evidence',''),language='text'); st.write('원문 일치:',bool(c.get('evidence_matched')))
            with st.expander('제외 자료'): 
                for x in a.get('rejected_articles',[]): st.write(x.get('translated_title',''),x.get('reason',''))
            st.subheader('자료 간 비교'); table(pd.DataFrame(a.get('comparisons',[]))); st.write('추가 확인 정보',a.get('missing_information',[]))
            download_json('AI 분석 다운로드',a,'multi_analysis_result.json','multi_da')
        else: st.info('AI 심층 분석 결과가 없습니다.')
    with tabs[3]:
        if p:
            st.write(p.get('overall_summary',''))
            for x in p.get('perspectives',[]):
                with st.expander(x['stakeholder']+' | '+stances.get(x['stance'],'판단 불가')):
                    st.caption(kinds.get(x['view_type'],'정보 부족')); st.write(x.get('main_interest','')); st.write(x.get('interpretation','')); st.write('이익',x.get('benefits',[])); st.write('위험',x.get('risks',[])); st.write('반론',x.get('counterargument','')); st.write('불확실성',x.get('uncertainty',''))
                    for e in x.get('evidence_details',[]): st.write(e['evidence_id'],e.get('content','')); st.code(e.get('original_evidence',''),language='text'); show_url(e)
            download_json('관점 분석 다운로드',p,'multi_perspective_result.json','multi_dp')
        else: st.info('관점 분석 결과가 없습니다.')
    with tabs[5]:
        st.caption('저장된 분석의 원래 토큰 사용량 (현재 세션 청구량과 다름)')
        for label,obj in [('AI 심층 분석',a),('관점 분석',p)]:
            if obj: st.write(label,obj.get('original_usage') or obj.get('usage',{}))
        st.subheader('현재 세션에서 성공한 요청 기록')
        history=st.session_state.get('prism_multi_usage',[])
        if history: table(pd.DataFrame(history))
        else: st.info('아직 기록된 AI 요청이 없습니다.')
        st.caption('실패한 API 요청의 청구량은 포함되지 않을 수 있습니다. 실제 금액은 OpenAI Usage에서 확인하세요.')
        st.markdown('[OpenAI API 사용량 확인](https://platform.openai.com/usage)')
    st.divider(); st.caption('PRISM AI | 원문 일치는 사실 검증이 아니며 점수는 사실 확률 또는 주가 방향을 의미하지 않습니다. 출처 독립성은 검증 전입니다.')


def main():
    st.set_page_config(page_title="PRISM AI",page_icon="🔷",layout="wide")
    mode=st.sidebar.radio("분석 모드",["다중 출처 분석","기존 뉴스 분석"],key="prism_app_mode")
    if mode == "다중 출처 분석":
        multi_app()
    else:
        legacy_app()

if __name__ == "__main__":
    main()
