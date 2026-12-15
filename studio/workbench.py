from __future__ import annotations
import argparse
import tkinter as tk
from tkinter import messagebox, simpledialog, ttk
from .core import Studio
from .frames import list_frame_batches
from .quality_review import review_quality_finding

class Workbench(ttk.Frame):
    def __init__(self, master, studio):
        super().__init__(master,padding=12); self.studio=studio; self.project_id=None; self.shot_id=None; self.finding_id=None
        self.pack(fill='both',expand=True); self.columnconfigure(0,weight=1); self.rowconfigure(1,weight=1)
        bar=ttk.Frame(self); bar.grid(row=0,column=0,sticky='ew',pady=(0,8)); ttk.Button(bar,text='Refresh',command=self.refresh).pack(side='left')
        for title,status in [('Pause project','PAUSED'),('Take control','USER_OVERRIDE'),('Release control','PRODUCTION')]: ttk.Button(bar,text=title,command=lambda s=status:self.set_status(s)).pack(side='left',padx=4)
        panes=ttk.Panedwindow(self,orient='horizontal'); panes.grid(row=1,column=0,sticky='nsew')
        self.projects=self._tree(panes,'Projects'); self.shots=self._tree(panes,'Shots'); self.batches=self._tree(panes,'Frame batches'); self.reviews=self._tree(panes,'Open review findings'); self.tasks=self._tree(panes,'Project tasks'); self.assets=self._tree(panes,'Project assets'); self.frames=self._tree(panes,'Shot frames')
        for frame,weight in ((self.projects[0],1),(self.shots[0],1),(self.batches[0],2),(self.reviews[0],2),(self.tasks[0],2),(self.assets[0],2),(self.frames[0],2)): panes.add(frame,weight=weight)
        self.projects[1].bind('<<TreeviewSelect>>',self._project_selected); self.shots[1].bind('<<TreeviewSelect>>',self._shot_selected); self.reviews[1].bind('<<TreeviewSelect>>',self._review_selected)
        actions=ttk.Frame(self); actions.grid(row=2,column=0,sticky='ew',pady=8); ttk.Label(actions,text='Reviewer:').pack(side='left'); self.reviewer=tk.StringVar(value='Animator'); ttk.Entry(actions,textvariable=self.reviewer,width=22).pack(side='left',padx=4)
        for label,decision in [('Accept','ACCEPTED'),('Reject','REJECTED'),('Resolve','RESOLVED')]: ttk.Button(actions,text=label,command=lambda d=decision:self.decide_finding(d)).pack(side='left',padx=4)
        self.refresh()
    @staticmethod
    def _tree(parent,title):
        frame=ttk.Labelframe(parent,text=title,padding=6); tree=ttk.Treeview(frame,show='tree',selectmode='browse'); tree.pack(fill='both',expand=True); return frame,tree
    def refresh(self):
        for tree in (self.projects[1],self.shots[1],self.batches[1],self.reviews[1],self.tasks[1],self.assets[1],self.frames[1]): tree.delete(*tree.get_children())
        for row in self.studio.list_projects(): self.projects[1].insert('','end',iid=row['id'],text=f"{row['name']} · {row['status']}")
        self._load_shots(); self._load_reviews(); self._load_tasks(); self._load_assets(); self._load_frames()
    def _project_selected(self,_event=None):
        selected=self.projects[1].selection(); self.project_id=selected[0] if selected else None; self.shot_id=None; self._load_shots(); self._load_reviews()
    def _load_shots(self):
        tree=self.shots[1]; tree.delete(*tree.get_children())
        if self.project_id:
            for row in self.studio.db.rows('SELECT id,title,sequence_no FROM shots WHERE project_id=? ORDER BY sequence_no',(self.project_id,)): tree.insert('','end',iid=row['id'],text=f"{row['sequence_no']:04d} · {row['title']}")
    def _shot_selected(self,_event=None):
        selected=self.shots[1].selection(); self.shot_id=selected[0] if selected else None; tree=self.batches[1]; tree.delete(*tree.get_children()); self._load_frames()
        if self.shot_id:
            for row in list_frame_batches(self.studio,self.project_id,self.shot_id): tree.insert('','end',text=f"{row['id']} · {row['status']} · {row['frame_count']} frames")
    def _load_reviews(self):
        tree=self.reviews[1]; tree.delete(*tree.get_children()); self.finding_id=None
        if self.project_id:
            rows=self.studio.db.rows("SELECT f.id,f.category,f.severity,f.frame_start,f.frame_end,s.title FROM quality_review_findings f JOIN shots s ON s.id=f.shot_id WHERE f.project_id=? AND f.status='OPEN' ORDER BY f.created_at",(self.project_id,))
            for row in rows: tree.insert('','end',iid=row['id'],text=f"{row['severity']} · {row['category']} · {row['title']} · {row['frame_start']}-{row['frame_end']}")
    def _load_tasks(self):
        tree=self.tasks[1]; tree.delete(*tree.get_children())
        if not self.project_id: return
        sql="SELECT id,title,role,status,priority FROM tasks WHERE project_id=? ORDER BY updated_at DESC"
        for row in self.studio.db.rows(sql,(self.project_id,)):
            tree.insert('','end',iid=row['id'],text=f"{row['status']} · {row['priority']} · {row['role']} · {row['title']}")
    def _load_assets(self):
        tree=self.assets[1]; tree.delete(*tree.get_children())
        if not self.project_id: return
        for row in self.studio.db.rows('SELECT id,kind,version,status,locked,notes FROM assets WHERE project_id=? ORDER BY kind,id',(self.project_id,)):
            locked='locked' if row['locked'] else 'unlocked'
            tree.insert('','end',iid=row['id'],text=f"{row['kind']} · v{row['version']} · {row['status']} · {locked} · {row['notes']}")
    def _review_selected(self,_event=None):
        selected=self.reviews[1].selection(); self.finding_id=selected[0] if selected else None
    def decide_finding(self,decision):
        if not self.finding_id: messagebox.showinfo('Select a finding','Select an open finding first.'); return
        note=''
        if decision=='REJECTED':
            note=simpledialog.askstring('Review note','Explain why this finding is rejected:',parent=self.winfo_toplevel())
            if note is None:return
        try: review_quality_finding(self.studio,self.finding_id,decision,self.reviewer.get().strip(),note); self._load_reviews()
        except Exception as exc: messagebox.showerror('Could not record review',str(exc))
    def _load_frames(self):
        tree=self.frames[1]; tree.delete(*tree.get_children())
        if self.shot_id:
            for row in self.studio.db.rows('SELECT frame_no,width,height,status,path FROM frames WHERE shot_id=? ORDER BY frame_no',(self.shot_id,)):
                tree.insert('','end',iid=str(row['frame_no']),text=f"{row['frame_no']:04d} · {row['status']} · {row['width']}×{row['height']} · {row['path']}")
    def set_status(self,status):
        if not self.project_id: messagebox.showinfo('Select a project','Select a project first.'); return
        try: self.studio.set_project_status(self.project_id,status); self.refresh()
        except Exception as exc: messagebox.showerror('Could not change project state',str(exc))
def main(argv=None):
    parser=argparse.ArgumentParser(description='Open the AI Animation Studio desktop workbench'); parser.add_argument('--root',default='./workspace'); args=parser.parse_args(argv)
    studio=Studio(args.root); root=tk.Tk(); root.title('AI Animation Studio · Workbench'); root.geometry('1100x650'); Workbench(root,studio); root.mainloop()
if __name__=='__main__': main()
