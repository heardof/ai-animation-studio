import pytest
from PIL import Image, ImageDraw
from studio.quality_checks import ImageQualityError, audit_image_quality


def test_blank_image_generates_human_review_candidate_without_mutation(tmp_path):
    path=tmp_path/'blank.png'; Image.new('RGB',(32,32),'white').save(path); before=path.read_bytes()
    result=audit_image_quality([path])
    assert result['images'][0]['findings']==['POSSIBLE_BLANK_FRAME','POSSIBLE_BLUR']
    assert result['review_required_count']==1 and result['automated_decision'] is False
    assert result['mutated_files'] is False and path.read_bytes()==before


def test_detailed_image_is_not_marked_blank(tmp_path):
    path=tmp_path/'drawing.png'; image=Image.new('RGB',(64,64),'white'); draw=ImageDraw.Draw(image)
    for x in range(0,64,4): draw.line((x,0,x,63),fill='black',width=2)
    image.save(path)
    result=audit_image_quality([path])
    assert 'POSSIBLE_BLANK_FRAME' not in result['images'][0]['findings']
    assert result['images'][0]['width']==64


def test_rejects_bad_threshold_and_corrupt_images(tmp_path):
    path=tmp_path/'broken.png'; path.write_bytes(b'not an image')
    with pytest.raises(ImageQualityError,match='threshold'):
        audit_image_quality([path],blank_stddev_threshold=99)
    with pytest.raises(ImageQualityError,match='Cannot inspect'):
        audit_image_quality([path])
