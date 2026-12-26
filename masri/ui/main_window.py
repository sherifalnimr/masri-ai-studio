import html
import logging
import os
import sqlite3
import subprocess
import sys
import threading
from pathlib import Path

import gradio as gr

from masri.core.jobs import Job
from masri.pictures import commons, painter
from masri.projects import manager
from masri.script.scenes import split_scenes
from masri.video import producer
from masri.voice import clones
from masri.voice.engine import BEST, FAST, VoiceError, get_engine

log = logging.getLogger("masri.ui")
ASSETS = Path(__file__).resolve().parents[1] / "assets"
STYLES = [("سبورة بيضا", "Whiteboard"), ("ستيكمان", "Stickman"), ("صور بتتحرك", "شرح بالصور")]
PICTURES = "شرح بالصور"
SAMPLE = "إزيك؟ أنا هقرا النص بتاعك بالصوت ده. إيه رأيك؟"
LETTERS_PER_SECOND = 13
_cancel = threading.Event()
video_job = Job("Video", producer.Cancelled, (producer.ProductionError, VoiceError))
picture_job = Job("Picture", painter.Stopped, commons.PictureError)
install_job = Job("Picture maker installation", painter.Stopped, commons.PictureError)


def file_url(name):
    return f"/gradio_api/file={(ASSETS / name).as_posix()}"


CSS = f"""
@font-face {{ font-family: Cairo; src: url("{file_url('fonts/Cairo.ttf')}"); font-weight: 200 1000; }}
.gradio-container {{ --ink:#1d2433; --line:#d9dde5; --go:#0f766e; max-width:1200px !important; margin:auto; }}
.dark .gradio-container, .dark.gradio-container {{ --ink:#eef1f6; --line:#3a4252; --go:#2aa79b; }}
.gradio-container, .gradio-container * {{ font-family: Cairo, "Geeza Pro", Tahoma, sans-serif; }}
.gradio-container .prose, .gradio-container input, .gradio-container textarea, .block-title, .status {{ direction:rtl; text-align:right; }}
#page {{ direction:rtl; width:100%; min-width:0; }}
.gradio-container, .gradio-container main, .gradio-container .column, .gradio-container .contain {{ width:100%; }}
#page .block, #page .block .wrap, #page label, #page .form {{ direction:rtl; }}
#page .icon-wrap {{ right:auto !important; left:12px !important; }}
#page .file-preview, #page audio, #page video, #sample, #recording {{ direction:ltr !important; }}
#sample *, #files * {{ direction:ltr; }}
#page label input[type=radio] {{ margin-inline-end:8px; }}
#top {{ align-items:end; border-bottom:1px solid var(--line); padding-bottom:14px; }}
#top h1 {{ font-size:28px; font-weight:800; margin:0; color:var(--ink); white-space:nowrap; }}
.step h2 {{ font-size:19px; font-weight:700; margin:0; color:var(--ink); }}
#script textarea {{ font-size:19px; line-height:1.95; min-height:380px; }}
#modes .wrap {{ display:grid; grid-template-columns:repeat(3,1fr); gap:12px; }}
#modes label {{ flex-direction:column; align-items:stretch; padding:8px; border:2px solid var(--line); border-radius:12px; cursor:pointer; background:transparent; }}
#modes label::before {{ content:""; aspect-ratio:16/9; border-radius:7px; background-size:cover; background-position:center; }}
#modes label:nth-child(1)::before {{ background-image:url("{file_url('previews/whiteboard.jpg')}"); }}
#modes label:nth-child(2)::before {{ background-image:url("{file_url('previews/stickman.jpg')}"); }}
#modes label:nth-child(3)::before {{ background-image:url("{file_url('previews/pictures.jpg')}"); }}
#modes label span {{ margin:6px 0 2px; font-weight:700; text-align:center; color:var(--ink); }}
#modes label input {{ position:absolute; opacity:0; }}
#modes label.selected, #modes label:has(input:checked) {{ border-color:var(--go); background:color-mix(in srgb, var(--go) 10%, transparent); }}
#modes label:has(input:focus-visible) {{ outline:3px solid var(--go); outline-offset:2px; }}
#go {{ background:var(--go); color:#fff; font-size:21px; font-weight:800; min-height:62px; border:0; }}
.dark #go {{ color:#06211e; }}
#go:hover {{ filter:brightness(1.08); }}
#go:disabled {{ filter:grayscale(.6); opacity:.65; }}
.status {{ padding:14px 16px; border-radius:10px; border:1px solid var(--line); font-size:17px; color:var(--ink); }}
.status.bad {{ border-color:#c2413b; }}
.status .bar {{ height:9px; border-radius:9px; background:var(--line); margin-top:10px; overflow:hidden; }}
.status .bar i {{ display:block; height:100%; background:var(--go); transition:width .3s; }}
#info {{ min-height:26px; }}
footer {{ display:none !important; }}
@media (max-width:760px) {{ #top h1 {{ font-size:22px; }} #script textarea {{ min-height:260px; }} }}
"""
THEME = gr.themes.Default(font=["Cairo", "Tahoma", "sans-serif"], font_mono=["Menlo", "monospace"])


def status(message, fraction=None, bad=False):
    bar = f'<div class="bar"><i style="width:{fraction * 100:.0f}%"></i></div>' if fraction is not None else ""
    return f'<div class="status{" bad" if bad else ""}" role="status">{html.escape(message)}{bar}</div>'


def voice_choices():
    kinds = {"male": "راجل", "female": "ست"}
    return ([(f"{name} (صوت منسوخ)", voice) for voice, name in clones.list_all()]
            + [(f"{v.name} ({kinds[v.gender]})", v.id) for v in get_engine().voices])


def valid_voice(voice):
    engine = get_engine()
    return voice if voice in {i for _, i in voice_choices()} else engine.default_voice


def picker(selected=None):
    return gr.Dropdown(choices=[(p.name, p.id) for p in manager.list_all()], value=selected)


def describe(text):
    scenes = split_scenes(text or "")
    if not scenes:
        return ""
    seconds = max(1, round(sum(len(s.text) for s in scenes) / LETTERS_PER_SECOND + len(scenes) / 2))
    length = f"{seconds} ثانية" if seconds < 90 else f"{round(seconds / 60, 1):g} دقيقة"
    return f"الفيديو هيبقى حوالي {length}، في {len(scenes)} مشهد."


def save(name, text, voice, style, project_id):
    """Creates or updates the project. Returns its id and name; nothing is saved without text."""
    text = text or ""
    if not text.strip():
        return project_id, (name or "").strip()
    name = (name or "").strip() or " ".join(text.split()[:5])
    if project_id is None or not manager.update(project_id, name, text, voice, style):
        project_id = manager.create(name, text, voice, style)
    return project_id, name


def fields(project):
    if project is None:
        return "", "", get_engine().default_voice, "Whiteboard", None
    known = {value for _, value in STYLES}
    return (project.name, project.script, valid_voice(project.voice_id),
            project.video_style if project.video_style in known else "Whiteboard", project.id)


def open_project(chosen, name, text, voice, style, project_id):
    """Saves what is on the page, then opens the chosen project (or an empty page)."""
    try:
        save(name, text, voice, style, project_id)
    except sqlite3.Error:
        log.exception("Saving failed")
        return picker(project_id), name, text, voice, style, project_id, status("لم يتم الحفظ، فمفتحناش المشروع التاني. جرّب تاني.", bad=True)
    project = manager.get(int(chosen)) if chosen else None
    return picker(project.id if project else None), *fields(project), ""


def new_project(*page):
    return open_project(None, *page)


def save_clicked(name, text, voice, style, project_id):
    if not (text or "").strip():
        return picker(project_id), name, project_id, status("اكتب النص الأول.", bad=True)
    try:
        project_id, name = save(name, text, voice, style, project_id)
    except sqlite3.Error:
        log.exception("Saving failed")
        return gr.skip(), name, project_id, status("لم يتم الحفظ. النص لسه موجود، جرّب تاني.", bad=True)
    return picker(project_id), name, project_id, status("المشروع اتحفظ.")


def restore(project_id, current):
    """Brings back the version before the last change. Pressing again swaps back."""
    earlier = manager.earlier_scripts(project_id) if project_id else []
    if not earlier:
        return current, status("مفيش نسخة أقدم من النص ده.", bad=True)
    return earlier[0], status("رجّعنا النسخة اللي قبلها. دوس احفظ لو عايزها.")


def hear(voice, steps):
    if video_job.busy or picture_job.busy:
        yield gr.skip(), status("استنى الشغل اللي ماشي يخلص الأول.", bad=True)
        return
    yield gr.skip(), status("بجهّز الصوت. أول مرة ممكن تاخد دقيقة.")
    try:
        audio, rate = producer._speak(SAMPLE, voice, steps)
        yield gr.Audio(value=(rate, (audio * 32767).astype("int16")), visible=True), ""
    except VoiceError as error:
        yield gr.skip(), status(str(error), bad=True)


def video_page(state, extra=None):
    """Outputs: picker, name, id, status, video, files, go, cancel, folder button."""
    keep = gr.skip()
    extra, busy = extra or (keep, keep, keep), state.kind == "busy"
    video, files, folder = gr.Video(visible=False), gr.File(visible=False), gr.Button(visible=False)
    if state.kind == "done":
        result = state.value
        note = status("الفيديو جاهز.")
        video = gr.Video(value=str(result.video), visible=True)
        files = gr.File(value=[str(f) for f in (result.video, result.subtitles, result.audio, result.credits) if f], visible=True)
        folder = gr.Button(visible=True)
    elif busy:
        note = status(f"{state.message}. تقدر تقفل الصفحة وترجعلها، الشغل مكمّل.", state.fraction)
    elif state.kind == "stopped":
        note = status("وقفنا الفيديو. الصوت اللي اتسجل محفوظ، فالمرة الجاية هتبقى أسرع.")
    elif state.kind == "failed":
        note = status(state.message, bad=True)
    else:
        note, video, files, folder = keep, keep, keep, keep
    return (*extra, note, video, files, gr.Button(interactive=not busy), gr.Button(visible=busy), folder)


def make_video(name, text, voice, style, images, quality, steps, project_id):
    keep = gr.skip()

    def refuse(message):
        return keep, name, project_id, status(message, bad=True), keep, keep, keep, keep, keep

    if not (text or "").strip():
        yield refuse("اكتب النص الأول.")
        return
    if picture_job.busy:
        yield refuse("استنى الصورة تخلص الأول، الجهاز ما يقدرش على الاتنين مع بعض.")
        return
    try:
        project_id, name = save(name, text, voice, style, project_id)
    except sqlite3.Error:
        log.exception("Saving failed")
        yield refuse("لم يتم الحفظ. النص لسه موجود، جرّب تاني.")
        return
    if not video_job.busy:
        _cancel.clear()
        video_job.start(producer.produce(name, text, voice, style, quality, list(images or []), _cancel, steps))
    first = (picker(project_id), name, project_id)
    for state in video_job.follow():
        yield video_page(state, first)
        first = None


def resume_video():
    """When the page is opened again: shows the running or last finished video."""
    if video_job.state.kind in ("busy", "done", "failed"):
        for state in video_job.follow():
            yield video_page(state)
    else:  # an empty answer would blank the buttons
        yield tuple(gr.skip() for _ in range(9))


def find_pictures(words):
    try:
        found = commons.search(words)
    except commons.PictureError as error:
        return gr.skip(), [], status(str(error), bad=True)
    if not found:
        return gr.Gallery(value=[], visible=False), [], status("ملقيناش صور. جرّب كلمة أبسط، أو اكتبها بالإنجليزي.", bad=True)
    return (gr.Gallery(value=[(p.preview, p.license) for p in found], visible=True, selected_index=None), found,
            status("دوس على أي صورة تعجبك عشان تنزل وتتضاف لصورك."))


def add_picture(found, chosen, event: gr.SelectData):
    chosen = [str(f) for f in chosen or []]
    try:
        saved = str(commons.download(found[event.index]))
    except commons.PictureError as error:
        return gr.skip(), status(str(error), bad=True)
    if Path(saved).name in {Path(f).name for f in chosen}:
        return gr.skip(), status("الصورة دي متضافة قبل كده.")
    return [*chosen, saved], status(f"الصورة نزلت واتضافت. عندك {len(chosen) + 1} صورة.")


def save_clone(name, owner, recording, read_aloud, may_use):
    """Outputs: note, voice list, list of own voices, recording, both agreements."""
    keep = gr.skip()
    try:
        voice = clones.create(name, owner, recording, read_aloud, may_use)
    except (clones.CloneError, producer.ProductionError) as error:
        return status(str(error), bad=True), *[keep] * 5
    return (status("الصوت اتحفظ واتاختار. دوس اسمع الصوت عشان تجرّبه."), gr.Dropdown(choices=voice_choices(), value=voice),
            gr.Dropdown(choices=[(n, i) for i, n in clones.list_all()], value=None), None, False, False)


def delete_clone(chosen, current):
    keep = gr.skip()
    if video_job.busy:
        return status("استنى الفيديو يخلص الأول.", bad=True), keep, keep
    try:
        clones.delete(chosen)
    except clones.CloneError as error:
        return status(str(error), bad=True), keep, keep
    get_engine().unload()  # forget what is held in memory too
    return (status("الصوت وتسجيلاته اتمسحوا. الفيديوهات اللي خلصت لسه موجودة."),
            gr.Dropdown(choices=voice_choices(), value=valid_voice(current)),
            gr.Dropdown(choices=[(n, i) for i, n in clones.list_all()], value=None))


def refresh_voices(current):
    return gr.Dropdown(choices=voice_choices(), value=valid_voice(current)), gr.Dropdown(choices=[(n, i) for i, n in clones.list_all()])


def painter_view():
    """Which half of the AI tab to show: install, or draw."""
    return gr.Column(visible=painter.supported() and not painter.ready()), gr.Column(visible=painter.ready())


def easel_page(state, messages):
    """Outputs: note, install button, draw button, stop button, setup, easel."""
    busy = state.kind == "busy"
    note = {"busy": lambda: status(f"{state.message} ({state.fraction:.0%})", state.fraction),
            "done": lambda: status(messages[0]), "stopped": lambda: status(messages[1]),
            "failed": lambda: status(state.message, bad=True)}[state.kind]()
    return (note, gr.Button(interactive=not busy), gr.Button(interactive=not busy), gr.Button(visible=busy), *painter_view())


INSTALL_MESSAGES = ("صانع الصور جاهز. اكتب وصف صورة وجرّبه.", "وقفنا التركيب. اللي نزل محفوظ، ودوس تاني عشان تكمّل.")
DRAW_MESSAGES = ("الصورة جاهزة واتضافت لصورك.", "وقفنا الرسم.")


def install_painter():
    install_job.start(painter.install())
    for state in install_job.follow():
        yield easel_page(state, INSTALL_MESSAGES)


def draw_picture(description, chosen):
    """Outputs: those of easel_page, then the drawn picture and the chosen pictures."""
    keep = gr.skip()
    if video_job.busy:
        yield status("استنى الفيديو يخلص الأول، الجهاز ما يقدرش على الاتنين مع بعض.", bad=True), *[keep] * 7
        return
    if not picture_job.busy:
        get_engine().unload()  # the voice and the picture model do not fit in memory together
        picture_job.start(painter.paint(description))
    for state in picture_job.follow():
        if state.kind == "done":
            yield (*easel_page(state, DRAW_MESSAGES), gr.Image(value=str(state.value), visible=True),
                   [*[str(f) for f in chosen or []], str(state.value)])
        else:
            yield *easel_page(state, DRAW_MESSAGES), keep, keep


def resume_easel():
    for job, messages in ((install_job, INSTALL_MESSAGES), (picture_job, DRAW_MESSAGES)):
        if job.busy:
            for state in job.follow():
                yield easel_page(state, messages)
            return
    yield (*[gr.skip()] * 4, *painter_view())


def cancel():
    _cancel.set()
    get_engine().stop()
    return status("بنوقف")


def open_folder():
    folder = str(producer.exports_dir())
    if sys.platform == "darwin":
        subprocess.Popen(["open", folder])
    elif sys.platform == "win32":
        os.startfile(folder)


def build():
    default = get_engine().default_voice
    with gr.Blocks(title="Masri AI Studio", fill_width=False) as demo:
        project_id = gr.State(None)
        with gr.Column(elem_id="page"):
            with gr.Row(elem_id="top"):
                gr.HTML("<h1>Masri AI Studio</h1>")
                project = gr.Dropdown(label="مشاريعك", choices=[], value=None, scale=2, min_width=240)
                new = gr.Button("مشروع جديد", scale=0, min_width=130)
            with gr.Row():
                with gr.Column(scale=5, min_width=340):
                    gr.HTML("<h2>1. اكتب النص</h2>", elem_classes="step")
                    name = gr.Textbox(label="اسم المشروع", placeholder="لو سبته فاضي هناخده من أول النص", rtl=True)
                    script = gr.Textbox(label="النص", placeholder="اكتب أو الصق النص هنا بالمصري", lines=11, max_lines=30,
                                        rtl=True, elem_id="script")
                    info = gr.Markdown(elem_id="info", rtl=True)
                    with gr.Row():
                        save_button = gr.Button("احفظ", size="md")
                        back_button = gr.Button("رجّع النص القديم", size="md")
                with gr.Column(scale=6, min_width=340):
                    gr.HTML("<h2>2. اختار الصوت</h2>", elem_classes="step")
                    with gr.Row(equal_height=True):
                        voice = gr.Dropdown(voice_choices(), value=default, label="الصوت", scale=3)
                        listen = gr.Button("اسمع الصوت", scale=1, min_width=120)
                    sample = gr.Audio(show_label=False, interactive=False, autoplay=True, visible=False, elem_id="sample")
                    speed = gr.Radio([("سريع", FAST), ("أدق، وبياخد ضعف الوقت", BEST)], value=FAST, label="سرعة تجهيز الصوت")
                    with gr.Accordion("استنسخ صوتك", open=False):
                        gr.Markdown(f"سجّل الجملة دي بصوتك العادي في مكان هادي، ولازم اللي يقراها يكون صاحب الصوت نفسه:\n\n"
                                    f"**{clones.CONSENT}**", rtl=True)
                        recording = gr.Audio(label="التسجيل", sources=["microphone", "upload"], type="filepath", elem_id="recording")
                        with gr.Row():
                            clone_name = gr.Textbox(label="اسم الصوت", placeholder="مثلاً: صوتي", rtl=True)
                            clone_owner = gr.Textbox(label="اسم صاحب الصوت", rtl=True)
                        read_aloud = gr.Checkbox(label="صاحب الصوت هو اللي قرا الجملة بنفسه")
                        may_use = gr.Checkbox(label="عندي إذنه أستخدم صوته، ومش هقلّد بيه حد أو أخدع بيه حد")
                        keep_clone = gr.Button("احفظ الصوت")
                        with gr.Row(equal_height=True):
                            mine = gr.Dropdown([], label="امسح صوت محفوظ", scale=3)
                            drop_clone = gr.Button("امسح نهائي", scale=1, min_width=110)
                        clone_note = gr.HTML()
                        gr.Markdown("التسجيل بيتحفظ على جهازك بس.", rtl=True)
                    gr.HTML("<h2>3. اختار شكل الفيديو</h2>", elem_classes="step")
                    style = gr.Radio(STYLES, value="Whiteboard", show_label=False, container=False, elem_id="modes")
                    images = gr.File(label="صورك، بالترتيب اللي هتظهر بيه", file_count="multiple",
                                     file_types=[".jpg", ".jpeg", ".png", ".webp"], visible=False)
                    with gr.Column(visible=False) as finder, gr.Tabs():
                      with gr.Tab("صور حقيقية مجانية"):
                        with gr.Row(equal_height=True):
                            words = gr.Textbox(label="دوّر على صور مجانية (محتاج إنترنت)", rtl=True, scale=3,
                                               placeholder="مثلاً: old book أو كتاب قديم")
                            find = gr.Button("دوّر", scale=1, min_width=90)
                        found = gr.State([])
                        note = gr.HTML()
                        gallery = gr.Gallery(visible=False, columns=4, height="auto", allow_preview=False, show_label=False,
                                             object_fit="cover", elem_id="gallery")
                        gr.Markdown("الصور من Wikimedia Commons، وبتتحفظ في Pictures/MasriAIStudio. أسماء أصحابها بتتكتب "
                                    "في ملف مع الفيديو، حطها في وصف الفيديو لما تنشره.", rtl=True)
                      with gr.Tab("ارسم صورة بالذكاء الاصطناعي"):
                        if not painter.supported():
                            gr.Markdown("الرسم بالذكاء الاصطناعي شغال على أجهزة Mac بمعالج Apple بس. "
                                        "استخدم الصور المجانية أو ارفع صورك.", rtl=True)
                        with gr.Column(visible=painter.supported() and not painter.ready()) as setup:
                            gr.Markdown("بيرسم صور على جهازك من غير إنترنت، بعد ما يتركّب مرة واحدة. التنزيل حوالي 4 جيجا، "
                                        "وممكن ياخد ساعة أو أكتر حسب سرعة النت. لو وقف، دوس تاني وهيكمّل.", rtl=True)
                            install = gr.Button("ركّب صانع الصور (4 جيجا)")
                        with gr.Column(visible=painter.ready()) as easel:
                            idea = gr.Textbox(label="اوصف الصورة (الإنجليزي بيطلع أدق)", rtl=True, lines=2,
                                              placeholder="photo of an old book on a wooden table, soft morning light")
                            draw = gr.Button("ارسم")
                            drawn = gr.Image(visible=False, interactive=False, show_label=False, height=260)
                        halt = gr.Button("وقّف", visible=False)
                        easel_note = gr.HTML()
                    quality = gr.Radio([("عالية 1080p", "1080p"), ("أسرع 720p", "720p")], value="1080p", label="الجودة")
            go = gr.Button("اعمل الفيديو", elem_id="go")
            state = gr.HTML()
            stop = gr.Button("وقّف", visible=False)
            video = gr.Video(label="الفيديو", visible=False, interactive=False)
            files = gr.File(label="الفيديو والترجمة والصوت", visible=False, interactive=False, file_count="multiple",
                            elem_id="files")
            folder = gr.Button("افتح فولدر الفيديوهات", visible=False)

        page = [name, script, voice, style, project_id]
        opened = [project, name, script, voice, style, project_id, state]
        demo.load(picker, outputs=project)
        project.input(open_project, [project, *page], opened)
        new.click(new_project, page, opened)
        save_button.click(save_clicked, page, [project, name, project_id, state])
        back_button.click(restore, [project_id, script], [script, state])
        script.change(describe, script, info, show_progress="hidden")
        style.change(lambda s: (gr.File(visible=s == PICTURES), gr.Column(visible=s == PICTURES)), style, [images, finder],
                     show_progress="hidden")
        for search in (find.click, words.submit):
            search(find_pictures, words, [gallery, found, note])
        easel_out = [easel_note, install, draw, halt, setup, easel]
        install.click(install_painter, outputs=easel_out, show_progress="hidden", concurrency_limit=None)
        gr.on([draw.click, idea.submit], draw_picture, [idea, images], [*easel_out, drawn, images],
              show_progress="hidden", concurrency_limit=None)
        halt.click(painter.stop)
        demo.load(resume_easel, outputs=easel_out, show_progress="hidden", concurrency_limit=None)
        gallery.select(add_picture, [found, images], [images, note])
        listen.click(hear, [voice, speed], [sample, state], concurrency_limit=1)
        go.click(make_video, [name, script, voice, style, images, quality, speed, project_id],
                 video_out := [project, name, project_id, state, video, files, go, stop, folder],
                 concurrency_limit=None, show_progress="hidden")
        demo.load(resume_video, outputs=video_out, concurrency_limit=None, show_progress="hidden")
        stop.click(cancel, outputs=state, show_progress="hidden")
        folder.click(open_folder)
        keep_clone.click(save_clone, [clone_name, clone_owner, recording, read_aloud, may_use],
                         [clone_note, voice, mine, recording, read_aloud, may_use])
        drop_clone.click(delete_clone, [mine, voice], [clone_note, voice, mine])
        demo.load(refresh_voices, voice, [voice, mine], show_progress="hidden")
    return demo


def launch(**options):
    producer.exports_dir().mkdir(parents=True, exist_ok=True)
    page = build().queue()
    page.launch(server_name="127.0.0.1", theme=THEME, css=CSS,
                allowed_paths=[str(ASSETS), str(producer.exports_dir()), str(commons.folder())], **options)
    return page
