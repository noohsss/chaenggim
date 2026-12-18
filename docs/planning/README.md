# 챙김 기획문서 세트

> v0.1 초안 · 2026-12-16
> 청년 정책을 신청부터 유지까지 챙겨 주는 AI 매니저 앱 "챙김"의 기획문서다. 설계(아키텍처, DB, API) 문서는 포함하지 않는다.

## 문서 목록

| 순서 | 문서 | 내용 |
| --- | --- | --- |
| 01 | [서비스 기획서](01-service-plan.md) | 서비스 정의, 배경과 문제, 목표·지표, 타깃, MVP 범위, 출시 단계, 핵심 가정 |
| 02 | [페르소나·사용자 시나리오](02-personas-scenarios.md) | 페르소나 3명, 시나리오 3개, 시나리오에서 나온 요구사항 |
| 03 | [기능 요구사항 정의서](03-requirements.md) | 기능 24개와 우선순위(P0~P2), MVP 기능의 완료 기준, 비기능 요구사항 |
| 04 | [IA·유저 플로우](04-ia-userflow.md) | 정보 구조도, 메뉴 구조표, 핵심·보조 유저 플로우 (mermaid) |
| 05 | [화면 기획](05-screens.md) | UX 원칙, 화면 공통 기준(글자·색·상태·권한), 화면 목록 11개, 주요 화면 6개 와이어프레임과 요소 설명 |
| 06 | [서비스 정책 정의서](06-service-policy.md) | 판정·근거 표시, AI 답변, 알림, 회원·개인정보, 정책 데이터 운영 정책 |
| 07 | [디자인 레퍼런스와 방향](07-design-references.md) | 레퍼런스 9곳에서 가져올 원칙, 디자인 방향(확정 로고·디테일·색·글꼴·문구), [디자인 시안](https://claude.ai/artifact/GmwqXXmZt5YDrYVuDE3chd) 링크 |

```
chaenggim-planning/
├── README.md
├── 01-service-plan.md
├── 02-personas-scenarios.md
├── 03-requirements.md
├── 04-ia-userflow.md
├── 05-screens.md
├── 06-service-policy.md
├── 07-design-references.md
├── brand/            # 확정 로고 SVG (곡선 엠블럼), candidates/ 다른 후보, old-concepts/ 이전 시안
└── wireframes/
    ├── s01-onboarding.svg
    ├── s02-home.svg
    ├── s05-eligibility-card.svg
    ├── s06-ask.svg
    ├── s08-my-board.svg
    └── s09-apply-prep.svg
```

## 보는 방법

- 04의 다이어그램은 mermaid 코드 블록이다. GitHub, Notion, Obsidian, VS Code(확장 설치 시)에서 그림으로 보인다.
- 05의 와이어프레임은 `wireframes/` 폴더의 SVG를 상대 경로로 불러온다. 폴더 구조를 유지한 채로 열어야 이미지가 보인다.

## 확정이 필요한 사항

- [ ] MVP 30개 정책 목록과 우선 지자체
- [ ] 판정 정확도 목표 95%와 알림·데이터 운영의 수치 기준 (06의 제안값)
- [ ] 비회원 판정 체험 범위 (현재 1회)
- [ ] 수익 모델 가설 (리서치에서는 청년센터·지자체 대상 B2G를 우선 가설로 제안)
- [ ] 출시 전 법률 검토 범위 (AI 기본법 표시 의무, 개인정보 처리, 공고 원문 이용 조건)

## 참고

- 근거 리서치: [챙김 서비스 방향 리서치](https://claude.ai/artifact/QPFUGNkquBqEtKZAWZFzZ2)
