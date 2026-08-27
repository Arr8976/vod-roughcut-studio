# 로컬 VOD 가편집 스튜디오 — 재구현 명세

원본 ChannelDNA / roughcut-bot 실행 파일은 쓰지 않는다.
이 문서는 **기능 로직만** 정리한 독립 명세다. 나중에 Cursor에게 이 파일을 주고 새로 만들면 된다.

원칙:

- 영상은 로컬에서만 처리한다. 외부 서버 업로드 없음.
- Discord 봇, PayApp 결제, 암호화 런처, 이슈 키워드 스크래퍼는 만들지 않는다.
- 원본 코드를 복사하지 않는다. 알고리즘만 재구현한다.

---

## 제품이 하는 일

긴 방송 VOD에서 **무음·루즈 구간을 잘라** 가편집 타임라인을 만들고, 그 타임라인에 **싱크가 맞는 자막**을 붙여 Premiere / DaVinci에서 바로 열어보게 한다.

사용자 흐름은 두 단계다.

1. **프로필** — 컷 리듬 파라미터를 정한다. (솔로 vs 합방)
2. **가편집** — 내 영상 + 프로필 → XML / FCPXML / SRT

---

## 광고 vs 실제 (원본에서 확인한 것)

원본 GUI의 “유튜브 링크 넣으면 딥러닝으로 발화 스타일 추출”은 **실제로 영상을 분석하지 않았다.** 링크 개수만 세고 아래 기본값을 저장했다.

재구현 1차는 그 허들을 빼고, **로컬 슬라이더 + 로컬 영상 분석**으로 간다.
유튜브 레퍼런스 분석은 2차 옵션이다.

---

## 1차 MVP 범위

반드시 만든다:

- 로컬 영상 선택 (mp4 / mkv / mov)
- 솔로 / 합방 모드
- 무음·에너지 기반 컷 마커
- faster-whisper 로컬 STT (컷 구간만)
- 컷 시퀀스 시간으로 SRT 리맵
- Premiere FCP7 XML (`xmeml` v4) + DaVinci FCPXML
- 진행률 로그 UI

1차에서 빼는 것:

- Discord / 클라우드 GPU / 결제
- 유튜브·치지직 다운로드
- 채팅 속도 융합 (치지직 chat API)
- 32포인트 모티프 매칭
- 화자 분리 다트랙 (합방은 2차)
- 가편집 MP4 렌더 (XML만으로 충분)

---

## 데이터 모델

### Profile

| 필드 | 솔로 기본 | 합방 기본 | 의미 |
| --- | --- | --- | --- |
| `avg_shot_length` | 3.8s | 2.2s | 목표 샷 길이. 윈도우 스케일에 씀 |
| `silence_tolerance` | 0.8s | 1.2s | 이보다 긴 침묵은 컷 후보 |
| `highlight_rms_threshold` | 0.95 | 1.10 | 하이라이트 에너지 문턱 (상대값) |
| `speech_density_weight` | 0.65 | 0.50 | 발화 밀도 가산 가중치 |
| `laughter_sensitivity` | 1.20 | 1.35 | 고역/웃음 대역 민감도 |
| `custom_vocab` | 채널명 | 채널명 | Whisper initial prompt 키워드 |

프로필은 SQLite에 저장. 유튜브 URL은 저장하지 않아도 된다.

### Marker

원본 타임라인 기준 keep 구간.

- `start_sec`, `end_sec`, `duration`
- `score` (융합 에너지)
- `label` (선택)

### SubtitleCue

원본 시간으로 먼저 생성한 뒤, export 때 시퀀스 시간으로 변환.

- `start_sec`, `end_sec`, `text`, `speaker` (2차는 `"메인"`만)

---

## 파이프라인 (가편집)

입력: 로컬 영상 경로, 프로필, 모드(solo/collab)

### 1. 오디오 추출

- ffmpeg로 16 kHz mono PCM을 메모리(또는 임시 wav)로 뽑는다.
- 영상 파일은 업로드하지 않는다.

### 2. 멀티밴드 에너지

1초 윈도우, 0.25초 hop.

밴드 (Butterworth SOS):

- vocal 300–3400 Hz (가중 0.50)
- presence 3400–7500 Hz (가중 0.25)
- bass 40–250 Hz (가중 0.10)
- onset(급격한 RMS 변화) (가중 0.15)

추가로:

- **speech density**: 40ms 서브프레임 중 에너지가 문턱을 넘는 비율
- **laughter-ish**: presence/vocal 비율이 0.4~2.5이고 vocal이 살아 있으면 가산

출력: 시간축 `tension[]`, `speech[]`, `laughter[]`

### 3. 융합 스코어 (로컬 전용, 채팅 없음)

```
density_boost = max(0, speech - 0.40) * speech_density_weight * 2
laughter_boost = laughter * laughter_sensitivity * 0.8
fused = tension * 0.55 + density_boost + laughter_boost
```

채팅 신호가 있을 때만 (2차):

- 채팅 곡선을 **2.5초 앞으로** 당긴다 (반응 지연 보정)
- solo: fused 0.80 + chat 0.20
- collab: fused 0.60 + chat 0.40

### 4. keep 구간 뽑기 (1차: 단순 VAD + 피크)

1차 권장 알고리즘 (원본의 그래프 매칭보다 단순하고 검증하기 쉬움):

1. `fused`가 로컬 백분위(예: 65~75) 아래이면서 `speech`가 낮은 구간을 침묵으로 본다.
2. `silence_tolerance`보다 긴 침묵은 버린다.
3. 남은 발화 덩어리를 keep 마커로 한다.
4. 마커 앞 0.15s lead-in, 뒤 0.25~0.45s lead-out (파열음·잔향 보존).
5. 40ms 프레임 에너지로 침묵 경계에 스냅.
6. 간격이 `silence_tolerance * 1.4` (1.0~2.5s 클램프)보다 가까우면 병합.
7. 한 덩어리 최대 길이는 30~90s (기본 65s).
8. 최소 길이 2초 미만은 버린다.
9. 인트로 보정: 앞 3분에 keep이 없으면 그 구간 fused 최댓값 근처 4~22초를 넣는다.
10. 아웃트로 보정: 마지막 5분에 keep이 없으면 동일.

원본은 여기에 32포인트 파형 템플릿 + Pearson/cosine/DTW 매칭을 얹었다.
그건 **2차 품질 개선**으로 둔다. 1차는 침묵 절삭만으로도 “가편집”이 된다.

### 5. 자막 (컷 구간만 STT)

- 모델: `faster-whisper` large-v3-turbo, 로컬, int8/float16, GPU 있으면 CUDA.
- 각 마커를 ±1.5s / +2.0s 패딩으로 잘라 STT.
- `initial_prompt`에 프로필 `custom_vocab` 상위 15개.
- 한국어. Kiwi 형태소로 문장 경계만 다듬어도 된다 (없어도 MVP 가능).
- 원본 시간축 cue를 만든다.

### 6. 시퀀스 동기화 SRT

원본 시간 → 가편집 타임라인 시간.

```
seq = 0
for marker in markers:
    for cue in cues:
        if cue.start in [marker.start - 0.3, marker.end - 0.05):
            new_start = seq + max(0, cue.start - marker.start)
            new_end   = seq + min(marker.dur - 0.05, cue.end - marker.start)
            keep if new_end > new_start
    seq += marker.dur
```

컷 경계 직전 0.05초에서 cue를 자른다 (프레임 블리드 방지).

파일명: `{영상stem}_자막.srt`
원본과 **같은 폴더**에 저장.

### 7. NLE 내보내기

같은 폴더에:

- `{stem}.xml` — Premiere FCP7 / xmeml v4
- `{stem}.fcpxml` — DaVinci
- 선택: `{stem}.srt`

XML 규칙:

- V1: keep 클립을 순서대로 이어 붙인 비디오
- A1: 같은 in/out의 오디오
- clip `in`/`out`은 **원본 프레임**, `start`/`end`는 **시퀀스 프레임**
- `file://localhost/` 절대경로. 미디어 파일명은 영상 stem과 같게 안내
- fps는 OpenCV/ffprobe로 읽고, 실패 시 60
- 해상도 1920x1080 시퀀스 메타 (실제 소스는 원본)

편집기는 XML과 영상 파일명이 같아야 링크가 산다. UI에 그 안내를 적는다.

---

## UI (1차)

데스크톱 창 하나. 브라우저 서버 불필요. (Python: PyWebview 또는 Tauri+로컬 엔진)

탭 2개:

**가편집**

- 파일 선택
- 프로필 드롭다운
- 솔로 / 합방
- 출력 체크: XML, FCPXML, SRT
- 시작 버튼, 퍼센트, 로그
- 끝나면 폴더 열기

**프로필**

- 이름
- 솔로/합방 프리셋 로드
- 슬라이더: 샷 길이, 침묵 허용, 에너지 문턱
- 커스텀 단어 (쉼표 구분)
- 저장 / 삭제

엔진 다운로드: Whisper 가중치는 Hugging Face에서 앱 데이터 폴더로 받는다.
진행률을 보여 준다. 영상은 올리지 않는다.

---

## 2차 (원하면)

우선순위 높은 순:

1. **화자 분리** — pyannote 또는 간단한 클러스터. SRT를 화자별 파일로, XML V2~V4 자막 트랙.
2. **로컬 레퍼런스 분석** — 내 편집본 몇 개를 넣어 ASL·침묵·RMS 문턱을 실제로 계산.
3. 32pt 모티프 매칭 (하이라이트 형태 유사도 ≥ 0.60, 윈도우 `asl*1.2` / `asl*2.5`).
4. 가편집 MP4 stream copy / 재인코딩.
5. 치지직 채팅 속도 융합 (VOD 번호가 파일명에 있을 때만, 선택).

유튜브 링크 분석은 저작권·다운로드 이슈가 있으니 기본 꺼둔다.
사용자가 로컬 파일을 넣는 쪽이 맞다.

---

## 기술 스택 제안

- Python 3.11
- ffmpeg (bundled or PATH)
- numpy / scipy
- faster-whisper
- sqlite3
- UI: pywebview + 작은 로컬 HTTP, 또는 Tauri + sidecar
- 배포: 서명된 설치 프로그램. PyInstaller one-file + 암호화 페이로드는 쓰지 않는다.

의존성에서 제외: discord.py, modal, PayApp, cryptography 런처, yt-dlp (1차).

---

## 완료 기준

- 4시간 VOD에서 침묵이 잘린 XML이 Premiere/DaVinci에 열린다.
- SRT가 잘린 타임라인 길이와 맞는다 (원본 4시간이 아님).
- 영상이 PC 밖으로 나가지 않는다. (Whisper 가중치 다운로드만 허용)
- 원본 ChannelDNA.exe를 실행하지 않아도 같은 작업을 할 수 있다.
