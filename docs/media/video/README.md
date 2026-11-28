# Side-by-side demo video

`manifest.json` holds only what the video shows: four takes and the scoreboard, taken from the two test logs, and the stopwatch scene, whose four numbers come from `study/timing/mac-trained-times.json`.
`render_side_by_side.py` reads the manifest beside it and draws 1920x1080 frames with Pillow, piped to ffmpeg.
Needs Python 3 with Pillow, ffmpeg, and the Inter and JetBrains Mono fonts (it falls back to `fc-match`).

Re-render the video (run from the repo root):

```
python3 docs/media/video/render_side_by_side.py --out docs/media/side-by-side.mp4
```

Rebuild the manifest from the logs (stock-with-manuals log first, trained log second). The stopwatch scene is read from `study/timing/mac-trained-times.json`; `--timing FILE` points it at another run:

```
python3 docs/media/video/extract_takes.py \
  study/evidence3/blind3-manual-plain-full/blind3_tools-manual-0bfdb932.jsonl.gz \
  study/evidence3/blind3-v3/blind3_tools-adapter-v3-453d531a.jsonl.gz
```

One poster frame: `... --poster docs/media/poster.png --poster-at 76.5`.

README GIF (takes 1 to 3, the stopwatch and the scoreboard):

```
ffmpeg -i docs/media/side-by-side.mp4 -filter_complex "[0:v]trim=4:52,setpts=PTS-STARTPTS[a];[0:v]trim=68:88,setpts=PTS-STARTPTS[b];[a][b]concat=n=2:v=1:a=0,fps=13,scale=1280:-1:flags=lanczos,split[s0][s1];[s0]palettegen=max_colors=96:stats_mode=diff[p];[s1][p]paletteuse=dither=bayer:bayer_scale=4:diff_mode=rectangle" raw.gif
gifsicle -O3 --lossy=80 raw.gif -o docs/media/side-by-side.gif
```
