import json

import pytest

from deploydiff.cost_estimator import estimate_costs
from deploydiff.models import ChangeAction, ChangeSource, DeployPlan, ResourceChange
from deploydiff.terraform_parser import parse_terraform_plan


def estimate(resource_type, action, before, after, pricing=None):
    plan = DeployPlan(
        source=ChangeSource.TERRAFORM,
        changes=[ResourceChange("synthetic.test",action,resource_type,"test",
                               ChangeSource.TERRAFORM,before,after)],
    )
    result=estimate_costs(plan,pricing)[0]
    return (result.monthly_cost_before,result.monthly_cost_after,result.description)


def test_rds_terraform_update():
    plan = parse_terraform_plan({"resource_changes":[{
        "address":"aws_db_instance.test","type":"aws_db_instance","name":"test",
        "change":{"actions":["update"],"before":{"instance_class":"db.t3.small"},
                  "after":{"instance_class":"db.t3.medium"}}
    }]})
    r=estimate_costs(plan)[0]
    assert (r.monthly_cost_before,r.monthly_cost_after,r.description)==(25,50,"+$25.00/mo")


@pytest.mark.parametrize("before,after", [
    (None,{"instance_type":"t3.medium"}),
    ({},{"instance_type":"t3.medium"}),
    ({"instance_type":"t3.medium"},None),
    ({"instance_type":"t3.medium"},{}),
    ({"instance_type":"t3.medium"},{"instance_type":"t3.medium"}),
])
def test_import_unchanged(before,after):
    assert estimate("aws_instance",ChangeAction.IMPORT,before,after)==(30,30,"no change")


def test_rds_custom_class_and_cloudformation(tmp_path):
    p=tmp_path/"prices.json"
    p.write_text(json.dumps({"AWS::RDS::DBInstance":{"db.custom.small":12,"db.custom.big":24}}))
    assert estimate("AWS::RDS::DBInstance",ChangeAction.UPDATE,
                    {"DBInstanceClass":"db.custom.small"},{"DBInstanceClass":"db.custom.big"},p)==(12,24,"+$12.00/mo")


@pytest.mark.parametrize("action,before,after,expected",[
    (ChangeAction.CREATE,None,{"instance_type":"t3.medium"},(0,30,"+$30.00/mo")),
    (ChangeAction.DELETE,{"instance_type":"t3.medium"},None,(30,0,"-$30.00/mo")),
    (ChangeAction.UPDATE,{"instance_type":"t3.micro"},{"instance_type":"t3.medium"},(7.5,30,"+$22.50/mo")),
    (ChangeAction.REPLACE,{"instance_type":"t3.micro"},{"instance_type":"t3.medium"},(7.5,30,"+$22.50/mo")),
])
def test_original_cost_semantics(action,before,after,expected):
    assert estimate("aws_instance",action,before,after)==expected
