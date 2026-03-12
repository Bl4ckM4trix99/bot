import os
import sys
from pathlib import Path
from typing import Dict, Any, Callable, List
from urllib.parse import urlparse

from rich.console import Console
from rich.panel import Panel
from rich.prompt import Prompt
from rich.table import Table
from rich import box
from rich.progress import Progress, BarColumn, TextColumn, DownloadColumn, TimeRemainingColumn

from yt_dlp import YoutubeDL


BASE_DOWNLOAD_DIR = Path("downloads")
YOUTUBE_DIR = BASE_DOWNLOAD_DIR / "youtube"
TIKTOK_DIR = BASE_DOWNLOAD_DIR / "tiktok"

console = Console()


def ensure_directories() -> None:
    """Ensure base download directories exist."""
    for path in (YOUTUBE_DIR, TIKTOK_DIR):
        path.mkdir(parents=True, exist_ok=True)


def is_valid_url(url: str, expected_hosts: List[str]) -> bool:
    """Basic URL validation against a list of expected host substrings."""
    try:
        parsed = urlparse(url)
    except Exception:
        return False

    if parsed.scheme not in ("http", "https"):
        return False

    host = (parsed.netloc or "").lower()
    return any(h in host for h in expected_hosts)


class Downloader:
    """Wrapper around yt-dlp with Rich progress display."""

    def __init__(self, base_dir: Path) -> None:
        self.base_dir = base_dir

    def _run_with_progress(self, label: str, urls: List[str], ydl_opts: Dict[str, Any]) -> None:
        """Run yt-dlp with a Rich progress bar."""
        ensure_directories()

        progress_columns = [
            TextColumn("[bold blue]{task.description}"),
            BarColumn(),
            TextColumn("{task.completed:.1f}%"),
            DownloadColumn(),
            TimeRemainingColumn(),
        ]

        with Progress(*progress_columns, console=console) as progress:
            task_id = progress.add_task(label, total=100.0)

            def hook(d: Dict[str, Any]) -> None:
                status = d.get("status")
                if status == "downloading":
                    percent_str = d.get("_percent_str", "0.0%").strip().replace("%", "")
                    try:
                        percent = float(percent_str)
                    except ValueError:
                        percent = 0.0
                    progress.update(task_id, completed=percent)
                elif status == "finished":
                    progress.update(task_id, completed=100.0)

            opts = dict(ydl_opts)
            existing_hooks = opts.get("progress_hooks") or []
            opts["progress_hooks"] = existing_hooks + [hook]

            try:
                with YoutubeDL(opts) as ydl:
                    ydl.download(urls)
            except Exception as exc:
                console.print(f"[bold red]Error during download:[/bold red] {exc}")
                raise


class YouTubeTools:
    def __init__(self) -> None:
        self.downloader = Downloader(YOUTUBE_DIR)

    def download_playlist(self) -> None:
        url = Prompt.ask("[bold cyan]Enter YouTube playlist URL[/bold cyan]").strip()
        if not is_valid_url(url, ["youtube.com", "youtu.be"]):
            console.print("[bold red]Invalid YouTube URL.[/bold red]")
            return

        console.print("[bold yellow]Fetching playlist information...[/bold yellow]")

        # First extract metadata to get playlist title
        try:
            with YoutubeDL({"quiet": True, "extract_flat": "in_playlist"}) as ydl:
                info = ydl.extract_info(url, download=False)
        except Exception as exc:
            console.print(f"[bold red]Failed to fetch playlist info:[/bold red] {exc}")
            return

        playlist_title = info.get("title") or "playlist"
        safe_title = "".join(c for c in playlist_title if c not in r'\/:*?"<>|').strip() or "playlist"
        target_dir = YOUTUBE_DIR / safe_title
        target_dir.mkdir(parents=True, exist_ok=True)

        ydl_opts = {
            "outtmpl": str(target_dir / "%(title)s.%(ext)s"),
            "format": "bv*+ba/best",
            "merge_output_format": "mp4",
        }

        try:
            self.downloader._run_with_progress(f"Playlist: {safe_title}", [url], ydl_opts)
        except Exception:
            # Error already printed
            return

        console.print(
            f"[bold green]Playlist download complete![/bold green] Saved to [bold]{target_dir}[/bold]"
        )

    def download_single_video(self) -> None:
        url = Prompt.ask("[bold cyan]Enter YouTube video URL[/bold cyan]").strip()
        if not is_valid_url(url, ["youtube.com", "youtu.be"]):
            console.print("[bold red]Invalid YouTube URL.[/bold red]")
            return

        target_dir = YOUTUBE_DIR
        target_dir.mkdir(parents=True, exist_ok=True)

        ydl_opts = {
            "outtmpl": str(target_dir / "%(title)s.%(ext)s"),
            "format": "bv*+ba/best",
            "merge_output_format": "mp4",
        }

        try:
            self.downloader._run_with_progress("YouTube video", [url], ydl_opts)
        except Exception:
            return

        console.print(
            f"[bold green]Video download complete![/bold green] Saved to [bold]{target_dir}[/bold]"
        )

    def convert_to_mp3(self) -> None:
        url = Prompt.ask("[bold cyan]Enter YouTube video URL to convert to MP3[/bold cyan]").strip()
        if not is_valid_url(url, ["youtube.com", "youtu.be"]):
            console.print("[bold red]Invalid YouTube URL.[/bold red]")
            return

        target_dir = YOUTUBE_DIR
        target_dir.mkdir(parents=True, exist_ok=True)

        ydl_opts = {
            "outtmpl": str(target_dir / "%(title)s.%(ext)s"),
            "format": "bestaudio/best",
            "postprocessors": [
                {
                    "key": "FFmpegExtractAudio",
                    "preferredcodec": "mp3",
                    "preferredquality": "192",
                }
            ],
            # Keep the original video? False means remove after conversion
            "keepvideo": False,
        }

        try:
            self.downloader._run_with_progress("YouTube to MP3", [url], ydl_opts)
        except Exception:
            return

        console.print(
            f"[bold green]MP3 conversion complete![/bold green] Files saved to [bold]{target_dir}[/bold]"
        )


class TikTokTools:
    def __init__(self) -> None:
        self.downloader = Downloader(TIKTOK_DIR)

    def download_by_username(self) -> None:
        username = Prompt.ask("[bold cyan]Enter TikTok username (without @)[/bold cyan]").strip().lstrip("@")
        if not username:
            console.print("[bold red]Username cannot be empty.[/bold red]")
            return

        target_dir = TIKTOK_DIR / username
        target_dir.mkdir(parents=True, exist_ok=True)

        url = f"https://www.tiktok.com/@{username}"

        ydl_opts = {
            "outtmpl": str(target_dir / "%(title)s.%(ext)s"),
            "format": "mp4/best",
        }

        try:
            self.downloader._run_with_progress(f"TikTok @{username}", [url], ydl_opts)
        except Exception:
            return

        console.print(
            f"[bold green]All available videos for @{username} downloaded![/bold green] "
            f"Saved to [bold]{target_dir}[/bold]"
        )

    def download_single_video(self) -> None:
        url = Prompt.ask("[bold cyan]Enter TikTok video URL[/bold cyan]").strip()
        if not is_valid_url(url, ["tiktok.com"]):
            console.print("[bold red]Invalid TikTok URL.[/bold red]")
            return

        target_dir = TIKTOK_DIR
        target_dir.mkdir(parents=True, exist_ok=True)

        ydl_opts = {
            "outtmpl": str(target_dir / "%(title)s.%(ext)s"),
            "format": "mp4/best",
        }

        try:
            self.downloader._run_with_progress("TikTok video", [url], ydl_opts)
        except Exception:
            return

        console.print(
            f"[bold green]TikTok video download complete![/bold green] Saved to [bold]{target_dir}[/bold]"
        )


class Menu:
    def __init__(self) -> None:
        self.youtube_tools = YouTubeTools()
        self.tiktok_tools = TikTokTools()

    def _print_main_menu(self) -> None:
        table = Table(title="Main Menu", box=box.ROUNDED, show_edge=True, show_header=False)
        table.add_column("Option", justify="center", style="bold cyan")
        table.add_column("Description", style="bold white")
        table.add_row("1", "YouTube")
        table.add_row("2", "TikTok")
        table.add_row("3", "Exit")
        console.print(Panel(table, title="[bold magenta]Media Downloader[/bold magenta]", expand=False))

    def _print_youtube_menu(self) -> None:
        table = Table(title="YouTube Tools", box=box.ROUNDED, show_edge=True, show_header=False)
        table.add_column("Option", justify="center", style="bold cyan")
        table.add_column("Description", style="bold white")
        table.add_row("1", "Download YouTube Playlist")
        table.add_row("2", "Download Single YouTube Video")
        table.add_row("3", "Convert YouTube Video to MP3")
        table.add_row("4", "Back")
        console.print(Panel(table, title="[bold magenta]YouTube[/bold magenta]", expand=False))

    def _print_tiktok_menu(self) -> None:
        table = Table(title="TikTok Tools", box=box.ROUNDED, show_edge=True, show_header=False)
        table.add_column("Option", justify="center", style="bold cyan")
        table.add_column("Description", style="bold white")
        table.add_row("1", "Download all videos from a username")
        table.add_row("2", "Download video from a TikTok link")
        table.add_row("3", "Back")
        console.print(Panel(table, title="[bold magenta]TikTok[/bold magenta]", expand=False))

    def _youtube_menu_loop(self) -> None:
        while True:
            self._print_youtube_menu()
            choice = Prompt.ask(
                "[bold green]Select an option[/bold green]",
                choices=["1", "2", "3", "4"],
                default="4",
            )
            if choice == "1":
                self.youtube_tools.download_playlist()
            elif choice == "2":
                self.youtube_tools.download_single_video()
            elif choice == "3":
                self.youtube_tools.convert_to_mp3()
            elif choice == "4":
                break

    def _tiktok_menu_loop(self) -> None:
        while True:
            self._print_tiktok_menu()
            choice = Prompt.ask(
                "[bold green]Select an option[/bold green]",
                choices=["1", "2", "3"],
                default="3",
            )
            if choice == "1":
                self.tiktok_tools.download_by_username()
            elif choice == "2":
                self.tiktok_tools.download_single_video()
            elif choice == "3":
                break

    def run(self) -> None:
        ensure_directories()
        console.print(
            Panel(
                "[bold magenta]Welcome to the Media Downloader CLI[/bold magenta]\n"
                "[white]Use this tool to download YouTube playlists, videos, convert to MP3, "
                "and grab TikTok content.[/white]",
                expand=False,
            )
        )
        while True:
            self._print_main_menu()
            choice = Prompt.ask(
                "[bold green]Select an option[/bold green]",
                choices=["1", "2", "3"],
                default="3",
            )
            if choice == "1":
                self._youtube_menu_loop()
            elif choice == "2":
                self._tiktok_menu_loop()
            elif choice == "3":
                console.print("[bold yellow]Goodbye![/bold yellow]")
                break


def main() -> None:
    # Ensure ffmpeg existence is not strictly required here, but yt-dlp will
    # surface a clear error if it is missing when needed (e.g. MP3 conversion).
    try:
        menu = Menu()
        menu.run()
    except KeyboardInterrupt:
        console.print("\n[bold yellow]Interrupted by user. Exiting...[/bold yellow]")
        sys.exit(1)


if __name__ == "__main__":
    main()
