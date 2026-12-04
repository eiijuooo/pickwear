import base64
import io
import unittest
from PIL import Image
from search_engine.validation import validate_request
from api_gateway.storage import Images


class UploadTests(unittest.TestCase):
    def test_truncated_jpeg_requires_full_pixel_decode(self):
        output=io.BytesIO();Image.new('RGB',(240,240),'blue').save(output,'JPEG')
        truncated=output.getvalue()[:-20]
        # JPEG header/verify alone can succeed while pixel decoding fails.
        with Image.open(io.BytesIO(truncated)) as image:image.verify()
        with self.assertRaises(ValueError):
            validate_request({'query':'셔츠','image_base64':base64.b64encode(truncated).decode()})
    def test_lifecycle_is_upload_only_and_preserves_existing_rules(self):
        previous={'ID':'unrelated-existing-rule','Status':'Enabled','Filter':{'Prefix':'external-temp/'},'Expiration':{'Days':20}}
        class Client:
            def get_bucket_lifecycle_configuration(self,**kwargs):return {'Rules':[previous]}
        class Store:
            client=Client();bucket='test'
            def call(self,method,**kwargs):self.result=kwargs['LifecycleConfiguration']['Rules']
        images=Images.__new__(Images);images.store=Store();images.lifecycle_ready=False
        images.ensure_upload_lifecycle()
        self.assertEqual(images.store.result[0],previous)
        self.assertEqual(images.store.result[1]['Filter'],{'Prefix':'uploads/'})
        self.assertEqual(images.store.result[1]['Expiration'],{'Days':7})
        self.assertTrue(images.lifecycle_ready)
