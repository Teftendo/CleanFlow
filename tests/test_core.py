import os
import time
from pathlib import Path
from threading import Event
import pytest
from cleanflow.core import scan_disk, scan_temp, recycle_candidates, Candidate, identity, human_size
from cleanflow.treemap import layout


def old_file(path, text='old'):
    path.write_text(text); t=time.time()-5*86400; os.utime(path,(t,t)); return path


def test_scan_old_only(tmp_path):
    p=old_file(tmp_path/'old.txt'); (tmp_path/'fresh.txt').write_text('fresh')
    assert [c.path for c in scan_temp(tmp_path,Event()).candidates]==[p]


def test_changed_file_not_recycled(tmp_path):
    p=old_file(tmp_path/'old'); result=scan_temp(tmp_path,Event()); p.write_text('changed')
    moved=[]; out=recycle_candidates(result,result.candidates,Event(),moved.append)
    assert not moved and out.moved==0 and len(out.errors)==1 and p.exists()


def test_approved_only_and_duplicate_selection(tmp_path):
    p=old_file(tmp_path/'old'); result=scan_temp(tmp_path,Event()); extra=old_file(tmp_path/'new')
    moved=[]; out=recycle_candidates(result,[*result.candidates,*result.candidates,Candidate(extra,identity(extra.stat()))],Event(),moved.append)
    assert moved==[str(p)] and out.moved==1 and len(out.errors)==1


def test_cancelled_scan_cannot_clean(tmp_path):
    old_file(tmp_path/'old'); cancel=Event(); cancel.set(); result=scan_temp(tmp_path,cancel)
    with pytest.raises(ValueError): recycle_candidates(result,[],Event(),lambda p:None)


def test_symlink_and_hardlink(tmp_path):
    root=tmp_path/'temp'; root.mkdir(); outside=old_file(tmp_path/'outside')
    try: (root/'link').symlink_to(outside); os.link(outside,root/'hard')
    except OSError: pytest.skip('links unavailable')
    result=scan_temp(root,Event()); assert not result.candidates
    assert scan_disk(root,Event()).total==outside.stat().st_size


def test_replaced_parent_rejected(tmp_path):
    root=tmp_path/'temp'; root.mkdir(); sub=root/'sub'; sub.mkdir(); old_file(sub/'old'); result=scan_temp(root,Event())
    sub.rename(tmp_path/'outside')
    try: sub.symlink_to(tmp_path/'outside',target_is_directory=True)
    except OSError: pytest.skip('symlinks unavailable')
    moved=[]; out=recycle_candidates(result,result.candidates,Event(),moved.append); assert not moved and len(out.errors)==1


def test_disk_nested(tmp_path):
    folder=tmp_path/'folder'; folder.mkdir(); (folder/'a').write_bytes(b'abc'); (tmp_path/'b').write_bytes(b'12345')
    res=scan_disk(tmp_path,Event()); assert res.total==8 and res.files==2 and len(res.items)==2


def test_recycle_errors(tmp_path):
    old_file(tmp_path/'old'); res=scan_temp(tmp_path,Event())
    def locked(_): raise PermissionError('locked')
    out=recycle_candidates(res,res.candidates,Event(),locked); assert out.moved==0 and len(out.errors)==1


def test_treemap_area():
    weights=[148,64,72,42,36,12,8,0]; rects=layout(weights,800,500)
    assert len(rects)==7
    for i,x,y,w,h in rects:
        assert w*h==pytest.approx(weights[i]/sum(weights)*400000)
        assert x>=0 and y>=0 and x+w<=800.000001 and y+h<=500.000001
    for i,(_,x,y,w,h) in enumerate(rects):
        for _,xx,yy,ww,hh in rects[i+1:]:
            assert min(x+w,xx+ww)-max(x,xx)<1e-6 or min(y+h,yy+hh)-max(y,yy)<1e-6
    assert layout([0],100,100)==[]


def test_human_size(): assert human_size(1024)=='1.00 KiB'
