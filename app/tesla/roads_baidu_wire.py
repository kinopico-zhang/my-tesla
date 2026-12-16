"""百度 Web 服务应答验形 (regeo v3 / directionlite v1): 只做「百度形状 →
内部共用形状」的翻译。内部 Regeocode (省市区/镇/adcode/门牌/POI/道路)
住 roads_amap_wire —— 全仓事实合约 (place_names 列 / region_tree /
place_naming 都吃它), 换厂商不动内部形状。

百度形状差异 (2026-12-16 用户 AK 实测定稿):
- regeo: status 是 int (0 = 成功; 高德 v3 是字符串 "1"); location 收
  coordtype=wgs84ll 零换算; addressComponent 的 street_number 是字符串
  (高德是 streetNumber 对象), town 即镇; pois[].distance 是字符串
  ("233"); roads 常空 (百度不保证给最近道路)。
- directionlite: coord_type=wgs84 入 + ret_coordtype=gcj02 出 (注意不带
  ll 后缀, 与地理编码族不同 —— 带了报 status 2 参数错) —— 服务端全程
  不碰 BD-09, 出参走 roads_gcj.gcj_to_wgs 归位; steps[].path 与高德
  同款 "lng,lat;lng,lat"。
"""
from typing import Annotated

from pydantic import BaseModel, BeforeValidator, Field, TypeAdapter

from .roads_amap_wire import Regeocode, _num_or_none, _to_text


class BaiduSpot(BaseModel):
    """百度 regeo pois/roads 里的一条: 名字 + 距离 (字符串, "233")。"""

    name: Annotated[str, BeforeValidator(_to_text)] = ""
    distance: Annotated[str, BeforeValidator(_to_text)] = ""


class BaiduAddress(BaseModel):
    """百度 regeo 的 addressComponent: street_number 是字符串 (街名/门牌
    号分开两个字段), town 即镇 (高德叫 township), city_level 标直辖市。"""

    province: Annotated[str, BeforeValidator(_to_text)] = ""
    city: Annotated[str, BeforeValidator(_to_text)] = ""
    district: Annotated[str, BeforeValidator(_to_text)] = ""
    town: Annotated[str, BeforeValidator(_to_text)] = ""
    adcode: Annotated[str, BeforeValidator(_to_text)] = ""
    street: Annotated[str, BeforeValidator(_to_text)] = ""
    street_number: Annotated[str, BeforeValidator(_to_text)] = ""


class BaiduRegeoResult(BaseModel):
    """百度 regeo 的 result 段 (raw 原文的来源)。"""

    formatted_address: Annotated[str, BeforeValidator(_to_text)] = ""
    addressComponent: BaiduAddress = Field(default_factory=BaiduAddress)
    pois: list[BaiduSpot] = Field(default_factory=list)
    roads: list[BaiduSpot] = Field(default_factory=list)


class BaiduRegeoResponse(BaseModel):
    """百度 regeo 应答 (status 0 = 成功; 百度 int, 与高德字符串不同)。"""

    status: int = -1
    message: str = ""
    result: BaiduRegeoResult | None = None


class BaiduStep(BaseModel):
    """directionlite 一步: path = "lng,lat;lng,lat;..." (gcj02 出参)。"""

    path: Annotated[str, BeforeValidator(_to_text)] = ""


class BaiduRoute(BaseModel):
    """directionlite 一条路线 (steps 拼整条折线)。"""

    steps: list[BaiduStep] = Field(default_factory=list)


class BaiduDirectionResult(BaseModel):
    """directionlite 的 result 段。"""

    routes: list[BaiduRoute] = Field(default_factory=list)


class BaiduDirectionResponse(BaseModel):
    """directionlite 应答 (status 0 = 成功)。"""

    status: int = -1
    message: str = ""
    result: BaiduDirectionResult | None = None


_BAIDU_REGEO = TypeAdapter(BaiduRegeoResponse)
_BAIDU_DIRECTION = TypeAdapter(BaiduDirectionResponse)


def to_regeocode(resp: BaiduRegeoResponse) -> Regeocode:
    """百度 regeo → 内部 Regeocode (raw 留空, 调用方回填 result 段原文)。

    走 model_validate(dict) 而不是直接传模型实例 —— 内部 wire 模型的
    BeforeValidator 校正器 (street_number 的 _obj_or_empty) 只认 dict
    入口, 传实例会被当垃圾换成空默认。"""
    r = resp.result
    if r is None:
        return Regeocode()
    ac = r.addressComponent
    return Regeocode.model_validate({
        "pois": [{"name": p.name, "distance": _num_or_none(p.distance)}
                 for p in r.pois],
        "roads": [{"name": p.name, "distance": _num_or_none(p.distance)}
                  for p in r.roads],
        "addressComponent": {
            "province": ac.province, "city": ac.city, "district": ac.district,
            "township": ac.town, "adcode": ac.adcode,
            "streetNumber": {"street": ac.street, "number": ac.street_number}},
        "formatted_address": r.formatted_address})
