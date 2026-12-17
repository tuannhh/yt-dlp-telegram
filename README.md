# MISA Download Tool + bot Telegram (yt-dlp)

Tải video chất lượng cao nhất và audio từ YouTube (kể cả playlist), Facebook, TikTok, Instagram, Vimeo, X... bằng [yt-dlp](https://github.com/yt-dlp/yt-dlp), qua hai cửa:

- **MISA Download Tool**: trang web cục bộ `http://localhost:4800` (dán nhiều link, theo dõi tiến độ, tải file về, đưa lên Google Drive).
- **Bot Telegram**: gửi link, chọn kiểu tải, nhận file. File lớn hơn 49 MB tự lên Google Drive và bot gửi link.

Cả hai chạy chung một tiến trình, tự chạy lúc **bật máy Windows** (tài khoản SYSTEM, không cần đăng nhập).

## Kiểu tải
Video tốt nhất (gốc, ghép mp4) · 1080p / 720p (H.264) · MP3 320k · Audio gốc (m4a/opus, không nén lại).

## Cài bằng file .exe (máy khác, không cần Python/git/ffmpeg)
Chạy `MISADownloadTool-Setup-<ngày>.exe` (cần quyền Administrator). Bộ cài chép chương trình kèm ffmpeg và Node.js vào `Program Files\MISA Download Tool`, đăng ký tác vụ chạy lúc bật máy (tài khoản SYSTEM, không cần đăng nhập) và mở http://localhost:4800 để nhập Telegram, Google Drive, thư mục lưu file.

- Dữ liệu (token, lịch sử, log) nằm ở `C:\ProgramData\XuongDownload` (tên thư mục giữ từ bản đầu để không mất cấu hình), chỉ SYSTEM và Administrators đọc được. File tải về mặc định ở `C:\Users\Public\Videos\MISA Download Tool`.
- yt-dlp tự kiểm tra bản mới khi khởi động (và có nút **Cập nhật yt-dlp** trong Thiết lập, lệnh `/update` trong bot).
- Cập nhật ứng dụng: **Thiết lập, Cài đặt chung, Ứng dụng** so phiên bản đang dùng (file `VERSION`) với bản phát hành mới nhất trên GitHub Releases của kho này. Có bản mới thì hiện chấm báo ở bánh răng, bấm **Cập nhật**: ứng dụng tải bộ cài (kiểm tra SHA-256 nếu GitHub cung cấp), chạy ngầm, tự khởi động lại; cấu hình và lịch sử được giữ nguyên.
- Gỡ cài đặt: Settings, Apps, MISA Download Tool (dữ liệu trong ProgramData được giữ lại).

Tự build bộ cài từ mã nguồn (cần Inno Setup 6, `.venv` đã cài đủ thư viện và `pyinstaller`, ffmpeg + ffprobe + node trong PATH):

```powershell
.\build_installer.ps1            # ra D:\yt-dlp-build\installer\MISADownloadTool-Setup-<ngày>.exe
```

Phát hành bản mới cho các máy tự cập nhật: build với số bản lớn hơn bản trước và thêm `-Release` (cần `gh auth login`). Lệnh tạo GitHub Release `v<số bản>` kèm file cài đặt; nhớ commit file `VERSION` đã được script ghi.

```powershell
.\build_installer.ps1 -Ver 2026.12.18 -Release
```

## Cài đặt từ mã nguồn (Windows)
Cần Python 3, git, ffmpeg, Node.js.

```powershell
git clone https://github.com/yt-dlp/yt-dlp.git yt-dlp
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e "yt-dlp[default]" python-telegram-bot python-dotenv google-api-python-client google-auth-oauthlib curl_cffi
.\install_autostart.ps1     # tác vụ chạy lúc bật máy (xin quyền Administrator)
```

Mở `Mo MISA Download Tool.cmd` (hoặc vào http://localhost:4800) rồi nhập cấu hình ngay trên trang:
- **Telegram**: dán token từ @BotFather, bấm Kết nối bot. Nhắn `/start` cho bot, người nhắn hiện trong trang để bấm **Cho phép**.
- **Google Drive**: làm theo hướng dẫn trong khung Google Drive (chọn file OAuth client JSON, đăng nhập Google).
- **Cài đặt**: thư mục lưu file, file cookies.txt.

(`setup.ps1` vẫn dùng được nếu muốn nhập token bằng dòng lệnh.) Khởi động lại dịch vụ: lệnh `/restart` trong bot, hoặc `restart_service.ps1`.

## Cấu hình `.env`
| Biến | Ý nghĩa |
|---|---|
| `TELEGRAM_BOT_TOKEN` | token từ @BotFather |
| `ALLOWED_USER_IDS` | ID Telegram được dùng bot (cách nhau dấu phẩy); người khác bị từ chối |
| `DOWNLOAD_DIR` | thư mục lưu file (mặc định `D:\yt-dlp-downloads`) |
| `FFMPEG_DIR` | thư mục chứa ffmpeg (tác vụ SYSTEM không tự tìm trong profile người dùng) |
| `COOKIES_FILE` | file cookies.txt cho link cần đăng nhập (Instagram, Facebook riêng tư, Vimeo...) |
| `MAX_PLAYLIST` | số video tối đa mỗi playlist (mặc định 300) |
| `TELEGRAM_API_BASE` | Bot API server cục bộ nếu muốn gửi file tới 2 GB |

## Google Drive
Tạo OAuth client loại **Desktop app** (bật Drive API), rồi vào mục Google Drive trên trang web, chọn file JSON và đăng nhập Google. Bot chỉ truy cập file do chính nó tạo (scope `drive.file`), thư mục `yt-dlp-bot`, tự xóa file cũ hơn 7 ngày.

## Bảo mật
Trang web chỉ nghe ở `127.0.0.1`, kiểm tra header `Host` và `X-Requested-With`. `.env`, `credentials.json`, `drive_token.json` không được đưa lên git.
