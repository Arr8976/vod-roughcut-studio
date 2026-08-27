# VOD Roughcut Studio

다시보기(VOD) 파일을 넣으면 **Premiere / DaVinci용 가편집 소스**를 만듭니다.

- 로컬에서만 처리합니다. 영상 파일은 업로드되지 않습니다.
- 결과는 `{파일이름}.xml`, `{파일이름}.fcpxml`, `{파일이름}_자막.srt` 입니다.
- XML을 편집기에 넣으면 원본에서 남긴 구간만 이어 붙은 시퀀스가 열립니다.

원본 ChannelDNA.exe와는 다른, 처음부터 다시 만든 프로그램입니다.

## 필요 환경

- Windows
- Python 3.11+
- 첫 실행 시 Whisper 모델이 다운로드됩니다 (자막을 켤 때). 영상은 나가지 않고 모델 가중치만 받습니다.

ffmpeg는 PATH에 있으면 그걸 쓰고, 없으면 `imageio-ffmpeg`가 포함한 바이너리를 씁니다.

## 설치

```powershell
cd vod-roughcut-studio
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

## 실행

```powershell
python run.py
```

또는

```powershell
python -m roughcut.gui
```

1. **가편집** 탭에서 다시보기 파일 선택
2. 솔로 / 합방 모드 선택
3. XML / FCPXML / SRT 체크
4. 가편집 시작
5. 같은 폴더에 생긴 XML을 Premiere 또는 DaVinci에 넣기

편집기에서 미디어가 오프라인이면, XML과 영상 파일을 **같은 폴더·같은 파일명**으로 두세요.

CLI:

```powershell
python -m roughcut.cli "D:\vod\stream.mp4" --mode solo
```

## 테스트

```powershell
python -m unittest discover -s tests -v
```

## 명세

자세한 컷 규칙과 자막 리맵은 `REBUILD_SPEC.md`를 보세요.
