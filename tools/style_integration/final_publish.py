"""Exact new candidate approval gate; does not deploy or change live settings."""
import argparse
import sys
from . import release_publish
from .final_baseline import OUT
from .paths import read,sha


def validate_approval(manifest,source,candidate):
    if source!=manifest['source_sha'] or candidate!=manifest['labels']['file_sha256']:
        raise ValueError('approval_not_for_this_candidate')
    if not source or manifest.get('operating_deployment_performed'):
        raise ValueError('expected_undeployed_candidate')


def main():
    parser=argparse.ArgumentParser(add_help=False)
    parser.add_argument('--publish',action='store_true')
    parser.add_argument('--expected-source-sha',default='')
    parser.add_argument('--expected-candidate-sha',default='')
    args,_=parser.parse_known_args()
    if args.publish:
        manifest=read(OUT/'deployment-manifest.json')
        validate_approval(manifest,args.expected_source_sha,args.expected_candidate_sha)
        if sha(OUT/'real-label-candidate.json')!=args.expected_candidate_sha:
            raise ValueError('candidate_bytes_changed')
    release_publish.OUT=OUT
    release_publish.main()
    if args.publish:
        from .final_manifest import release_manifest
        release_manifest()


if __name__=='__main__':main()
