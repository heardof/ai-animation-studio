"""Safe, parameterized FFmpeg export for registered Shot frames."""
from __future__ import annotations
import hashlib, json, os, shutil, subprocess, tempfile
from pathlib import Path
from .util import run_text

class RenderError(ValueError): pass

_ALLOWED={'.mp4':('libx264','yuv420p'),'.mov':('libx264','yuv420p'),'.mkv':('libx264','yuv420p'),'.webm':('libvpx-vp9','yuv420p')}
_ALLOWED_AUDIO={'.wav','.mp3','.aac','.m4a','.flac','.ogg','.opus'}
_AUDIO_CODECS={'.mp4':'aac','.mov':'aac','.mkv':'aac','.webm':'libopus'}

def _sha(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''): h.update(block)
    return h.hexdigest()

def render_shot(studio,shot_id:str,output_path:str|Path,ffmpeg_path:str|None=None,timeout_seconds:int=1800,audio_path:str|Path|None=None,crf:int|None=None):
    shot=studio.db.one('SELECT * FROM shots WHERE id=?',(shot_id,))
    if not shot: raise RenderError('Shot not found')
    project=studio.db.one('SELECT id FROM projects WHERE id=?',(shot['project_id'],))
    project_root=(studio.root/studio.config['projects_dir']/project['id']).resolve()
    frames=studio.db.rows('SELECT frame_no,path,width,height FROM frames WHERE shot_id=? ORDER BY frame_no',(shot_id,))
    if not frames: raise RenderError('Shot has no registered frames')
    numbers=[int(x['frame_no']) for x in frames]
    if numbers!=list(range(numbers[0],numbers[-1]+1)): raise RenderError('Shot frame sequence has gaps; refusing render')
    paths=[]
    for frame in frames:
        p=Path(frame['path']).expanduser(); p=p if p.is_absolute() else (studio.root/p)
        resolved=p.resolve()
        if p.is_symlink() or not resolved.is_relative_to(project_root) or not resolved.is_file():
            raise RenderError(f"Frame is missing, linked or outside project storage: {frame['frame_no']}")
        paths.append(resolved)
    sizes={(x['width'],x['height']) for x in frames}
    if len(sizes)!=1: raise RenderError('Shot frames have inconsistent registered dimensions')
    output=Path(output_path).expanduser().resolve(); suffix=output.suffix.lower()
    if suffix not in _ALLOWED: raise RenderError('Output must be .mp4, .mov, .mkv or .webm')
    max_crf = 63 if suffix == '.webm' else 51
    if crf is not None:
        if isinstance(crf, bool) or not isinstance(crf, int) or not (0 <= crf <= max_crf):
            raise RenderError(f'CRF must be an integer between 0 and {max_crf}')
    resolved_audio=None
    if audio_path is not None:
        ap=Path(audio_path).expanduser(); ap=ap if ap.is_absolute() else (studio.root/ap)
        resolved_audio=ap.resolve()
        if ap.is_symlink() or not resolved_audio.is_relative_to(project_root) or not resolved_audio.is_file():
            raise RenderError('Audio file is missing, linked or outside project storage')
        if resolved_audio.suffix.lower() not in _ALLOWED_AUDIO:
            raise RenderError('Unsupported audio format')
    executable=ffmpeg_path or shutil.which('ffmpeg')
    if not executable: raise RenderError('FFmpeg executable was not found; use --ffmpeg-path')
    output.parent.mkdir(parents=True,exist_ok=True)
    fd,list_name=tempfile.mkstemp(prefix='aianim-frames-',suffix='.txt',dir=output.parent); os.close(fd); listing=Path(list_name)
    temp=output.with_name(output.stem+'.partial'+suffix)
    codec,pixfmt=_ALLOWED[suffix]
    if codec=='libx264':
        try:
            enc_probe=run_text([str(executable),'-hide_banner','-encoders'],10,check=False)
            enc_text=enc_probe.stdout or ''
            if enc_probe.returncode==0 and 'libx264' not in enc_text:
                for alt in ('libopenh264','h264_mf','mpeg4'):
                    if alt in enc_text:
                        codec=alt
                        break
        except (OSError, subprocess.SubprocessError):
            pass
    audio_codec=_AUDIO_CODECS[suffix] if resolved_audio else None
    try:
        # concat demuxer escaping: quote the path and escape embedded apostrophes.
        lines=[]
        for path in paths:
            escaped=str(path).replace("'", "'\\\\''")
            lines.append("file '"+escaped+"'")
            lines.append('duration '+str(1.0/int(shot['fps'])))
        lines.append("file '"+str(paths[-1]).replace("'", "'\\\\''")+"'")
        listing.write_text('\n'.join(lines)+'\n',encoding='utf-8')
        cmd=[str(executable),'-hide_banner','-loglevel','error','-y','-f','concat','-safe','0','-i',str(listing)]
        if resolved_audio:
            cmd.extend(['-i',str(resolved_audio)])
        cmd.extend(['-r',str(int(shot['fps'])),'-frames:v',str(len(frames)),'-c:v',codec,'-pix_fmt',pixfmt])
        if crf is not None and codec in ('libx264','libvpx-vp9'):
            cmd.extend(['-crf',str(crf)])
        if resolved_audio:
            cmd.extend(['-c:a',audio_codec,'-shortest'])
        cmd.append(str(temp))
        completed=run_text(cmd,max(1,min(int(timeout_seconds),7200)),check=False)
        if completed.returncode or not temp.is_file() or temp.stat().st_size==0:
            raise RenderError('FFmpeg failed: '+(completed.stderr or 'empty output')[-2000:])
        probe=shutil.which('ffprobe')
        metadata={}
        if probe:
            check=run_text([probe,'-v','error','-show_entries','stream=codec_type,codec_name,width,height,r_frame_rate,sample_rate,channels','-show_entries','format=duration','-of','json',str(temp)],30,check=False)
            if check.returncode: raise RenderError('ffprobe could not validate rendered output: '+check.stderr[-1000:])
            metadata=json.loads(check.stdout)
        os.replace(temp,output)
        report={'schema_version':1,'shot_id':shot_id,'project_id':shot['project_id'],'frame_start':numbers[0],'frame_end':numbers[-1],
                'frame_count':len(frames),'fps':int(shot['fps']),'width':next(iter(sizes))[0],'height':next(iter(sizes))[1],
                'output':str(output),'sha256':_sha(output),'size_bytes':output.stat().st_size,'ffmpeg':str(executable),
                'codec':codec,'crf':crf,'audio':str(resolved_audio) if resolved_audio else None,
                'audio_sha256':_sha(resolved_audio) if resolved_audio else None,'audio_codec':audio_codec,
                'probe':metadata,'status':'VERIFIED'}
        report_path=output.with_suffix(output.suffix+'.report.json')
        report_path.write_text(json.dumps(report,ensure_ascii=False,sort_keys=True,indent=2),encoding='utf-8')
        return report
    finally:
        listing.unlink(missing_ok=True); temp.unlink(missing_ok=True)
