import unittest
from api_gateway.outfit_completion import role
from api_gateway.outfit_observations import records,observation


class BoundObservationTests(unittest.TestCase):
    def test_actual_layer_requires_both_bound_image_context_and_registered_role(self):
        item=dict(records()['2100515']['binding'])
        self.assertTrue(role(item)['base_layer_required'])
        self.assertFalse(role({**item,'source_image_url':'changed-image'})['base_layer_required'])
        self.assertIsNone(observation({**item,'name':'different-option'}))

    def test_high_neck_and_unobserved_knit_vests_not_blanket_rejected(self):
        item=dict(records()['7337894']['binding'])
        self.assertFalse(role(item)['base_layer_required'])
        self.assertFalse(role({**item,'item_id':'unobserved'})['base_layer_required'])


if __name__=='__main__':unittest.main()
